import asyncio
import hashlib
import importlib.util
from argparse import Namespace
from pathlib import Path

import httpx
import pandas as pd
import pytest

from ppc import runtime
from ppc.data import images

REPO = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("run_pipeline", REPO / "scripts" / "run_pipeline.py")
rp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rp)


# ------------------------------------------------------------------ runtime
def test_detect_environments(monkeypatch) -> None:
    for var in ("COLAB_RELEASE_TAG", "KAGGLE_KERNEL_RUN_TYPE"):
        monkeypatch.delenv(var, raising=False)
    assert runtime.detect() in {"local", "colab"}  # colab only if google.colab is imported
    monkeypatch.setenv("KAGGLE_KERNEL_RUN_TYPE", "Interactive")
    assert runtime.detect() == "kaggle"
    monkeypatch.setenv("COLAB_RELEASE_TAG", "release-x")
    assert runtime.detect() == "colab"
    monkeypatch.delenv("PPC_STORAGE", raising=False)
    assert runtime.storage_root("colab") == Path("/content/drive/MyDrive/ppc")
    monkeypatch.setenv("PPC_STORAGE", "/tmp/x")
    assert runtime.storage_root() == Path("/tmp/x")


def test_link_storage_is_idempotent_and_safe(tmp_path) -> None:
    repo, store = tmp_path / "repo", tmp_path / "store"
    (repo / "data").mkdir(parents=True)
    out = runtime.link_storage(repo, store)
    assert set(out) == set(runtime.LINKS)
    assert (repo / "data/raw").is_symlink() and (store / "raw").is_dir()
    assert runtime.link_storage(repo, store) == out  # second run changes nothing
    # a real folder with files is never deleted
    (repo / "checkpoints").unlink()
    (repo / "checkpoints").mkdir()
    (repo / "checkpoints" / "w.pt").write_bytes(b"x")
    with pytest.raises(RuntimeError, match="non-empty"):
        runtime.link_storage(repo, store)


def test_metadata_has_reproducibility_fields() -> None:
    m = runtime.metadata()
    for k in ("timestamp_utc", "environment", "git_sha", "git_dirty", "python", "cuda_available"):
        assert k in m


# ------------------------------------------------------------------ image fetcher
JPEG = b"\xff\xd8\xff fake jpeg bytes"


def handler(request: httpx.Request) -> httpx.Response:
    url = str(request.url)
    if url.endswith("ok.jpg") or url.endswith("dup.jpg"):
        return httpx.Response(200, content=JPEG, headers={"content-type": "image/jpeg"})
    if url.endswith("page.jpg"):
        return httpx.Response(200, content=b"<html>", headers={"content-type": "text/html"})
    return httpx.Response(404)


def test_fetch_is_resumable_and_keyed_by_sha(tmp_path) -> None:
    urls = ["https://x/ok.jpg", "https://x/gone.jpg", "https://x/page.jpg"]
    t = httpx.MockTransport(handler)
    idx = asyncio.run(images.fetch_urls(urls, tmp_path, transport=t))
    st = idx.set_index("url")["status"]
    assert st["https://x/ok.jpg"] == "ok" and st["https://x/gone.jpg"] == "http:404"
    assert st["https://x/page.jpg"] == "not_image"
    sha = hashlib.sha256(JPEG).hexdigest()
    assert (tmp_path / sha[:2] / f"{sha}.jpg").read_bytes() == JPEG
    calls = []

    def counting(req):
        calls.append(str(req.url))
        return handler(req)

    asyncio.run(images.fetch_urls(urls, tmp_path, transport=httpx.MockTransport(counting)))
    assert "https://x/ok.jpg" not in calls  # already fetched: skipped on resume


def test_apply_fills_hashes_and_flags_cross_split_duplicates(tmp_path) -> None:
    urls = ["https://x/ok.jpg", "https://x/dup.jpg", "https://x/gone.jpg"]
    idx = asyncio.run(images.fetch_urls(urls, tmp_path, transport=httpx.MockTransport(handler)))
    df = pd.DataFrame(
        {
            "item_id": ["a", "b", "c", "d"],
            "image_url": [*urls, None],
            "split": ["train", "test", "train", "val"],
        }
    )
    out, rep = images.apply(df, idx)
    assert out["image_sha256"].notna().tolist() == [True, True, False, False]
    assert rep["status"] == {"http:404": 1, "no_url": 1, "ok": 2}
    assert rep["duplicate_groups_across_splits"] == 1  # same bytes in train and test


# ------------------------------------------------------------------ pipeline runner
def test_pipeline_config_is_valid() -> None:
    stages = rp.load()
    assert stages[0]["name"] == "finevip.download"
    assert all(isinstance(s["outputs"], list) and s["outputs"] for s in stages)
    assert any(s.get("gpu") for s in stages)


def test_status_planned_todo_done(tmp_path) -> None:
    assert rp.status({"module": "ppc.does_not_exist", "outputs": ["x"]}, tmp_path) == "planned"
    s = {"module": "ppc.data.finevip", "outputs": ["out.json"]}
    assert rp.status(s, tmp_path) == "todo"
    (tmp_path / "out.json").write_text("{}")
    assert rp.status(s, tmp_path) == "done"


def test_run_skips_done_and_stops_on_failure(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("PPC_STORAGE", str(tmp_path / "store"))
    ok = {"name": "a", "phase": 1, "run": "echo hi > a.txt", "outputs": ["a.txt"]}
    bad = {"name": "b", "phase": 1, "run": "exit 3", "outputs": ["b.txt"]}
    log = rp.run([ok], dry_run=False, force=False, repo=tmp_path)
    assert log[0]["returncode"] == 0 and (tmp_path / "a.txt").exists()
    assert rp.run([ok], dry_run=False, force=False, repo=tmp_path)[0]["before"] == "done"
    with pytest.raises(SystemExit) as e:
        rp.run([bad], dry_run=False, force=False, repo=tmp_path)
    assert e.value.code == 3
    assert list((tmp_path / "store" / "runs").glob("*/pipeline.json"))


def test_select_by_phase_and_name() -> None:
    stages = rp.load()
    p1 = rp.select(stages, Namespace(stages=None, phase=1, all=False))
    assert p1 and all(s["phase"] == 1 for s in p1)
    with pytest.raises(SystemExit):
        rp.select(stages, Namespace(stages=["nope"], phase=None, all=False))


def test_waiting_and_failed_outputs_removed(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("PPC_STORAGE", str(tmp_path / "store"))
    w = {"name": "w", "phase": 1, "run": "true", "outputs": ["w.txt"], "needs": ["in.csv"]}
    assert rp.status(w, tmp_path) == "waiting"
    assert rp.run([w], dry_run=False, force=False, repo=tmp_path)[0]["before"] == "waiting"
    half = {"name": "h", "phase": 1, "run": "echo partial > h.json; exit 1", "outputs": ["h.json"]}
    with pytest.raises(SystemExit):
        rp.run([half], dry_run=False, force=False, repo=tmp_path)
    assert not (tmp_path / "h.json").exists()  # a failed stage never looks "done"
