"""Per-category results (D-067), policy sandbox, results/datasets views and the metadata-only
SQLite history (D-065)."""

import json
import sqlite3
from datetime import UTC, datetime, timedelta

import pytest
import yaml
from fastapi.testclient import TestClient

from ppc.api import reports
from ppc.api.main import create_app
from ppc.api.settings import REPO, Settings

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
CAPTION = "Back from the hospital, insulin again. Our new address is 12 Elm street."
KEY = "test-browser-key-0123456789abcdef"
MOCK_POLICY = yaml.safe_load((REPO / "policy" / "rules.mock.yaml").read_text())


@pytest.fixture
def app_with_history(tmp_path):
    db = tmp_path / "h" / "history.sqlite"
    settings = Settings(history_db=str(db), history_days=30)
    return TestClient(create_app(settings)), db


def analyze(c: TestClient, save: bool, key: str | None = KEY, caption: str = CAPTION, **data):
    headers = {"X-PPC-Client": key} if key else {}
    form = {"caption": caption, "variant": "M2", "save_history": str(save).lower()}
    form.update(data)
    return c.post("/analyze", files={"image": ("x", PNG)}, data=form, headers=headers)


# ---------------------------------------------------------------- per-category results
def test_categories_cover_every_policy_category_with_threshold_from_the_file() -> None:
    c = TestClient(create_app(Settings()))
    body = analyze(c, save=False).json()
    cats = {x["category"]: x for x in body["categories"]}
    assert set(cats) == set(MOCK_POLICY["categories"])
    health = cats["health"]
    assert health["detected"] and health["evidence"] == "caption"
    assert health["action"] == "request_review" and health["rule_id"] == "M03"
    lows = [r["when"]["score_at_least"] for r in MOCK_POLICY["rules"] if r["category"] == "health"]
    assert health["threshold"] == min(lows) and health["above_threshold"]
    assert cats["religion"] == {
        **cats["religion"],
        "detected": False,
        "score": 0.0,
        "action": "no_warning",
        "above_threshold": False,
    }
    assert body["analysis_id"] is None  # not saved unless asked


def test_policy_off_uses_the_baseline_threshold() -> None:
    c = TestClient(create_app(Settings()))
    body = analyze(c, save=False, policy_on="false").json()
    base = MOCK_POLICY["baseline"]["warn_at_least"]
    assert all(x["threshold"] == base and x["rule_id"] is None for x in body["categories"])


# ---------------------------------------------------------------- policy sandbox
def test_simulate_applies_the_real_engine_and_stores_nothing(tmp_path) -> None:
    c = TestClient(create_app(Settings()))
    scores = [
        {"category": "health", "score": 0.7, "evidence": "image"},
        {"category": "financial", "score": 0.9, "evidence": "caption"},
    ]
    r = c.post("/policy/simulate", json={"policy": MOCK_POLICY, "scores": scores})
    assert r.status_code == 200
    d = r.json()["decision"]
    assert d["action"] == "request_review" and d["policy_version"] == MOCK_POLICY["version"]
    fin = next(x for x in r.json()["categories"] if x["category"] == "financial")
    assert fin["action"] == "specific_warning" and fin["rule_id"] == "M06"


def test_simulate_reports_schema_errors_without_echoing_input() -> None:
    c = TestClient(create_app(Settings()))
    bad = json.loads(json.dumps(MOCK_POLICY))
    bad["rules"][0]["action"] = "block"
    bad["rules"][0]["when"]["score_below"] = 0.95
    bad["rules"][0]["reason"] = "SECRET-REASON-MARKER text"
    r = c.post("/policy/simulate", json={"policy": bad, "scores": []})
    assert r.status_code == 422 and r.json()["detail"] == "invalid policy"
    assert "SECRET-REASON-MARKER" not in r.text
    assert any("uncertain band" in e["msg"] for e in r.json()["errors"])


def test_simulate_rejects_unknown_categories() -> None:
    c = TestClient(create_app(Settings()))
    r = c.post(
        "/policy/simulate",
        json={
            "policy": MOCK_POLICY,
            "scores": [{"category": "x", "score": 1, "evidence": "image"}],
        },
    )
    assert r.status_code == 422 and r.json()["detail"] == "invalid scores"


# ---------------------------------------------------------------- results / datasets
def test_results_say_not_available_instead_of_inventing_numbers(tmp_path) -> None:
    res = reports.results(None, root=tmp_path)
    assert res["served_model"]["available"] is False
    for split in ("val", "test"):
        assert res["evaluation"][split]["available"] is False
        assert "ppc.evaluation.run" in res["evaluation"][split]["command"]


def test_results_pass_through_a_p5_run_without_error_lists(tmp_path) -> None:
    out = tmp_path / "results" / "p5" / "val"
    out.mkdir(parents=True)
    run = {
        "split": "val",
        "rehearsal": True,
        "models": ["M1"],
        "provenance": {"git_sha": "abc", "timestamp_utc": "t", "host": "secret-host"},
        "by_source": {"finevip": {"n_posts": 3, "rq1": {"M1": {}}, "errors": [{"id": "x"}]}},
    }
    (out / "evaluation.json").write_text(json.dumps(run))
    ev = reports.evaluation("val", root=tmp_path)
    assert ev["available"] and ev["rehearsal"]
    assert "errors" not in ev["by_source"]["finevip"]
    assert "host" not in ev["provenance"]


def test_datasets_come_from_committed_reports_without_local_paths() -> None:
    c = TestClient(create_app(Settings()))
    body = c.get("/datasets").json()
    by_id = {d["id"]: d for d in body["datasets"]}
    assert set(by_id) == {"finevip", "prism"}
    fv = json.loads((REPO / "results/p1/finevip_load.json").read_text())
    assert by_id["finevip"]["counts"]["images"] == fv["images"]
    assert "C:/" not in json.dumps(body) and 'manifest"' not in json.dumps(body)


def test_datasets_labels_section_reads_p1_reports_and_never_the_test_split(tmp_path) -> None:
    body = TestClient(create_app(Settings())).get("/datasets").json()
    lab = body["labels"]
    assert [c["id"] for c in lab["taxonomy"]] == ["C1", "C2", "C3", "C4", "C5"]
    m = json.loads((REPO / "results/p1/mapping_check.json").read_text())
    assert lab["mapping"]["mapped"] == m["mapped"]
    assert "test" not in lab["finevip_targets"]
    assert lab["gate_frozen"] is False
    # a test block in a report is still dropped; missing reports say so
    p1 = tmp_path / "results" / "p1"
    p1.mkdir(parents=True)
    audit = {"datasets": {"finevip": {"target_category_counts": {"test": {"items": 1}}}}}
    (p1 / "audit.json").write_text(json.dumps(audit))
    empty = reports.labels(root=tmp_path)
    assert empty["finevip_targets"] == {} and empty["mapping"] is None
    assert reports.labels(root=tmp_path / "none")["available"] is False
    assert empty["power"] is None


def test_datasets_labels_power_block_from_pilot_report(tmp_path) -> None:
    from ppc.labels import power
    from ppc.labels.taxonomy import CATEGORIES

    # a power.json as the pilot stage writes it (D-102); the test split's projection is dropped
    sheets = {"pilot_a": {"n_done": 40, "categories": {}}}
    est = {c.id: {"prevalence": 0.05, "ci95": [0.01, 0.16]} for c in CATEGORIES}
    sizes = {"train": 1074, "val": 230, "test": 230}
    proj = power.project({"pilot_a": {"categories": est}}, sizes, {"Health": "high"})
    doc = {
        "basis": "pilot",
        "min_val_positives": 20,
        "split_sizes": sizes,
        "sheets": sheets,
        "projection": proj,
        "flagged": ["C3"],
        "flagged_high_risk": ["C3"],
        "provenance": {"git_sha": "abc", "timestamp_utc": "t", "environment": "local"},
    }
    p1 = tmp_path / "results" / "p1"
    p1.mkdir(parents=True)
    (p1 / "power.json").write_text(json.dumps(doc))
    lab = reports.labels(root=tmp_path)
    pw = lab["power"]
    assert lab["available"] and pw["val_posts"] == 230 and pw["pilot_posts"] == {"pilot_a": 40}
    c3 = next(c for c in pw["categories"] if c["id"] == "C3")
    assert c3["tier"] == "high" and c3["val_expected"] == 11.5 and c3["below_min"] is True
    assert "test" not in json.dumps(pw["categories"]) and pw["flagged_high_risk"] == ["C3"]


# ---------------------------------------------------------------- history
def test_history_is_off_without_a_database() -> None:
    c = TestClient(create_app(Settings()))
    assert c.get("/version").json()["history"] is False
    assert analyze(c, save=True).json()["analysis_id"] is None
    assert c.get("/history", headers={"X-PPC-Client": KEY}).status_code == 503


def test_history_saves_metadata_only_on_opt_in(app_with_history) -> None:
    c, db = app_with_history
    assert analyze(c, save=False).json()["analysis_id"] is None
    body = analyze(c, save=True).json()
    item_id = body["analysis_id"]
    assert item_id
    page = c.get("/history", headers={"X-PPC-Client": KEY}).json()
    assert page["total"] == 1 and page["items"][0]["action"] == body["action"]
    raw = db.read_bytes()
    for secret in (b"hospital", b"insulin", b"Elm street", PNG, KEY.encode()):
        assert secret not in raw  # no caption, image or raw browser key in the file
    with sqlite3.connect(db) as con:
        cols = {r[1] for r in con.execute("PRAGMA table_info(analyses)")}
    assert not cols & {"caption", "image", "image_hash", "sha256", "ip", "spans", "region"}


def test_history_is_scoped_per_browser_and_deletable(app_with_history) -> None:
    c, _ = app_with_history
    item_id = analyze(c, save=True).json()["analysis_id"]
    other = {"X-PPC-Client": "another-browser-key-000000000"}
    assert c.get(f"/history/{item_id}", headers=other).status_code == 404
    assert c.get("/history", headers=other).json()["total"] == 0
    assert c.get("/history", headers={"X-PPC-Client": "short"}).status_code == 400
    mine = {"X-PPC-Client": KEY}
    assert c.get(f"/history/{item_id}", headers=mine).json()["id"] == item_id
    assert c.delete(f"/history/{item_id}", headers=mine).json() == {"deleted": 1}
    assert c.delete(f"/history/{item_id}", headers=mine).status_code == 404
    analyze(c, save=True)
    analyze(c, save=True)
    assert c.delete("/history", headers=mine).json() == {"deleted": 2}


def test_history_search_filter_and_pagination(app_with_history) -> None:
    c, _ = app_with_history
    h = {"X-PPC-Client": KEY}
    analyze(c, save=True)  # request_review (health)
    analyze(c, save=True, caption="nice sunset")  # no_warning
    analyze(c, save=True, caption="my salary went to the bank")  # financial
    assert c.get("/history?action=no_warning", headers=h).json()["total"] == 1
    assert c.get("/history?q=M03", headers=h).json()["total"] == 1
    p = c.get("/history?limit=2&offset=2", headers=h).json()
    assert p["total"] == 3 and len(p["items"]) == 1
    assert c.get("/history?action=nonsense", headers=h).status_code == 422


def test_history_retention_purges_old_rows(app_with_history) -> None:
    c, db = app_with_history
    analyze(c, save=True)
    old = (datetime.now(UTC) - timedelta(days=31)).isoformat()
    with sqlite3.connect(db) as con:
        con.execute("UPDATE analyses SET created_at = ?", (old,))
    assert c.get("/history", headers={"X-PPC-Client": KEY}).json()["total"] == 0


# ---------------------------------------------------------------- modality comparison (D-072)
def test_compare_returns_image_caption_and_combined_views_from_one_upload() -> None:
    c = TestClient(create_app(Settings()))
    body = analyze(c, save=False, variant="M4", compare="true").json()
    views = {v["view"]: v for v in body["comparison"]}
    assert [v["detector"] for v in body["comparison"]] == ["M1", "M2", "M4"]
    assert all(v["available"] for v in views.values())
    assert all(f["evidence"] == "image" for f in views["image"]["findings"])
    assert all(f["evidence"] == "caption" for f in views["caption"]["findings"])
    assert views["caption"]["action"] == "request_review"  # health in the caption (M03)
    assert views["combined"]["action"] == body["action"]  # the main answer is the combined view
    assert views["combined"]["categories"] == body["categories"]


def test_compare_is_off_by_default_and_never_saved(app_with_history) -> None:
    c, _ = app_with_history
    assert analyze(c, save=False).json()["comparison"] is None
    analyze(c, save=True, variant="M4", compare="true")
    page = c.get("/history", headers={"X-PPC-Client": KEY}).json()
    assert page["total"] == 1 and page["items"][0]["detector"] == "M4"  # one entry, main result


def test_api_modules_import_without_pandas() -> None:
    # the API image installs base dependencies only (no pandas); /datasets once crashed on it
    import subprocess
    import sys

    code = (
        "import sys; sys.modules['pandas'] = None\n"
        "import ppc.api.main, ppc.api.reports\n"
        "assert ppc.api.reports.labels()['taxonomy']\n"
    )
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=REPO)
    assert r.returncode == 0, r.stderr


def test_datasets_labels_quality_block_from_d118_reports(tmp_path) -> None:
    p1 = tmp_path / "results" / "p1"
    p1.mkdir(parents=True)
    assert reports.labels(root=tmp_path)["quality"] is None
    ag = {
        "n_items": 40,
        "below_gate": ["C4"],
        "categories": {
            "C4": {"name": "Financial Information", "kappa": 0.4, "pabak": 0.9, "meets_gate": False}
        },
    }
    (p1 / "pilot_agreement.json").write_text(json.dumps(ag))
    (p1 / "practice_a.json").write_text(json.dumps({"share_correct": 0.9, "passed": True}))
    (p1 / "quality_a.json").write_text(
        json.dumps({"done": 10, "timing": {"sessions": 2}, "warnings": ["w"]})
    )
    q = reports.labels(root=tmp_path)["quality"]
    assert q["practice"][0] == {
        "annotator": "A", "share_correct": 0.9, "correct": None, "decisions": None,
        "passed": True,
    }  # fmt: skip
    pilot = q["agreements"][0]
    assert pilot["kind"] == "pilot" and pilot["categories"][0]["pabak"] == 0.9
    assert q["annotators"][0]["sessions"] == 2 and q["data_card"] is False


def test_datasets_labels_progress_and_mapping_rows(tmp_path) -> None:
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "label_mapping.csv").write_text(
        "source_dataset,source_label,unit,decision,target_category,risk_tier\n"
        "finevip,Health Condition-H,image,map,Health,high\n"
        "finevip,Public-H,image,exclude,,\n"
        "prism,x,post,map,Health,high\n"
    )
    d = reports.labels(root=tmp_path)
    assert d["mapping_rows"] == [
        {"source_label": "Health Condition-H", "decision": "map", "target_id": "C3",
         "target": "Health", "tier": "high"},
        {"source_label": "Public-H", "decision": "exclude", "target_id": None, "target": None,
         "tier": None},
    ]  # fmt: skip
    assert all(s["status"] == "open" for s in d["progress"])
    p1 = tmp_path / "results" / "p1"
    p1.mkdir(parents=True)
    (p1 / "practice_a.json").write_text(json.dumps({"share_correct": 0.9, "passed": True}))
    (p1 / "pilot_agreement.json").write_text(json.dumps({"categories": {}}))
    st = {s["id"]: s["status"] for s in reports.labels(root=tmp_path)["progress"]}
    assert st["practice"] == "in_progress" and st["pilot"] == "done" and st["freeze"] == "open"
