from fastapi.testclient import TestClient

from ppc.api.main import app

client = TestClient(app)


def test_health_ok() -> None:
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_version_has_required_fields() -> None:
    body = client.get("/version").json()
    assert set(body) == {
        "app_version",
        "git_sha",
        "environment",
        "policy_version",
        "detector",
        "model",
        "variants",
        "history",
    }
    assert body["detector"] == "mock" and body["model"] is None
