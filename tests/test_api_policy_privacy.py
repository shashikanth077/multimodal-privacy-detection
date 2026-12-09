"""GET /policy serves exactly the policy /analyze applies (D-062); no response is cacheable
(D-063); the ops scripts (load test, privacy check) work against the real app (D-061)."""

from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient

from ppc.api import mock
from ppc.api.main import create_app
from ppc.api.settings import Settings
from ppc.ops import load_test, privacy_check

PNG = load_test.TINY_PNG


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(create_app(Settings(cors_origins=["https://web.example"])))


def test_policy_endpoint_matches_the_served_policy(client: TestClient) -> None:
    r = client.get("/policy")
    assert r.status_code == 200
    body = r.json()
    served = mock.load_policy()
    assert body["version"] == served.version == client.get("/version").json()["policy_version"]
    assert [x["id"] for x in body["rules"]] == [x.id for x in served.rules]
    assert all(x["reason"] and x["source"] for x in body["rules"])


@pytest.mark.parametrize("path", ["/health", "/version", "/policy"])
def test_no_response_is_cacheable(client: TestClient, path: str) -> None:
    assert client.get(path).headers["cache-control"] == "no-store"


def test_analyze_is_not_cacheable(client: TestClient) -> None:
    r = client.post("/analyze", files={"image": ("p.png", PNG, "image/png")}, data={"caption": "x"})
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"


def _transport() -> httpx.ASGITransport:
    return httpx.ASGITransport(app=create_app(Settings(cors_origins=["https://web.example"])))


def test_load_test_reports_latency_percentiles() -> None:
    res = load_test.run("http://api.test", n=20, concurrency=4, transport=_transport())
    assert res["requests"] == 20 and res["errors"] == 0
    assert 0 < res["latency_ms"]["p50"] <= res["latency_ms"]["p95"] <= res["latency_ms"]["max"]
    assert res["status_counts"] == {"200": 20}


def test_privacy_check_passes_on_the_app() -> None:
    app = create_app(Settings(cors_origins=["https://web.example"]))
    res = privacy_check.run(
        "http://api.test", "https://web.example", client=TestClient(app, base_url="http://api.test")
    )
    assert res["passed"], res["checks"]
    names = {c["name"] for c in res["checks"]}
    assert {"no_store", "cors_foreign_origin_refused", "errors_do_not_echo_input"} <= names
    assert res["marker"] and len(res["marker"]) >= 16  # used to search the logs afterwards


def test_privacy_check_fails_when_cors_is_open() -> None:
    open_app = create_app(Settings(cors_origins=["*"]))
    res = privacy_check.run(
        "http://api.test",
        "https://web.example",
        client=TestClient(open_app, base_url="http://api.test"),
    )
    assert not res["passed"]
    failed = [c["name"] for c in res["checks"] if not c["ok"]]
    assert failed == ["cors_foreign_origin_refused"]


# ------------------------------------------------------------------ release check (D-059)
def _policy(status: str) -> object:
    from ppc.policy.schema import Policy

    p = mock.load_policy().model_dump()
    p["status"] = status
    return Policy.model_validate(p)


INTERIM = {"model": "interim-m1-clip-b32-v0.1", "policy": "policy/rules.interim.yaml"}
FROZEN = {"model": "m4-early-v1", "policy": "policy/rules.yaml"}


@pytest.mark.parametrize(
    ("env", "ref", "serving", "status", "tags", "on_master", "problems"),
    [
        ("staging", "refs/heads/master", {"model": None}, "mock", [], True, 0),
        ("prod", "refs/tags/v0.2.0", INTERIM, "interim", [], True, 0),
        ("prod", "refs/heads/master", INTERIM, "interim", [], True, 1),  # not a tag
        ("prod", "refs/tags/v0.2.0", INTERIM, "interim", [], False, 1),  # not on master
        ("prod", "refs/tags/v0.2.0", {"model": None, "policy": "x"}, "mock", [], True, 2),
        ("prod", "refs/tags/v1.0.0", INTERIM, "interim", [], True, 3),  # thesis demo rules
        ("prod", "refs/tags/v1.0.0", FROZEN, "frozen", ["policy-v1.0"], True, 0),
    ],
)
def test_release_check(env, ref, serving, status, tags, on_master, problems) -> None:
    from ppc.ops.release_check import check

    errs = check(env, ref, serving, _policy(status), tags, on_master)
    assert len(errs) == problems, errs
