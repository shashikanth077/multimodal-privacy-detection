"""Reusing the released encoder (D-088): hashes checked, nothing written on a mismatch."""

import hashlib

import httpx
import pytest

from ppc.models import encoder_release as er

ONNX, SPEC = b"onnx-bytes", b'{"arch": "ViT-B-32"}'


def _transport(files: dict[str, bytes]) -> httpx.MockTransport:
    def handle(req: httpx.Request) -> httpx.Response:
        name = req.url.path.rsplit("/", 1)[-1]
        return httpx.Response(200, content=files[name]) if name in files else httpx.Response(404)

    return httpx.MockTransport(handle)


def _sums(**over: bytes) -> bytes:
    files = {"encoder.onnx": ONNX, "encoder.json": SPEC, **over}
    return "".join(f"{hashlib.sha256(v).hexdigest()}  {k}\n" for k, v in files.items()).encode()


def test_fetch_writes_verified_files_and_records_the_release(tmp_path) -> None:
    t = _transport({"SHA256SUMS": _sums(), "encoder.onnx": ONNX, "encoder.json": SPEC})
    rep = er.fetch("model-x", tmp_path, transport=t)
    assert (tmp_path / "encoder.onnx").read_bytes() == ONNX
    assert rep["release"] == "model-x" and (tmp_path / "source.json").exists()


def test_fetch_refuses_a_hash_mismatch_and_writes_nothing(tmp_path) -> None:
    t = _transport({"SHA256SUMS": _sums(), "encoder.onnx": b"tampered", "encoder.json": SPEC})
    with pytest.raises(SystemExit, match="sha256"):
        er.fetch("model-x", tmp_path, transport=t)
    assert not (tmp_path / "encoder.onnx").exists()


def test_fetch_refuses_a_missing_release(tmp_path) -> None:
    with pytest.raises(SystemExit, match="HTTP 404"):
        er.fetch("model-x", tmp_path, transport=_transport({}))


def test_parse_sums_accepts_binary_marker() -> None:
    assert er.parse_sums("ab12  encoder.onnx\ncd34 *encoder.json\n") == {
        "encoder.onnx": "ab12",
        "encoder.json": "cd34",
    }
