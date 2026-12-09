import json
import tempfile

import pytest
from fastapi.testclient import TestClient

from ppc.api import upload
from ppc.api.main import app
from ppc.api.schemas import AnalyzeResponse

client = TestClient(app)
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPEG = b"\xff\xd8\xff\xe0" + bytes(range(256)) * 4


def post(image=PNG, caption="", variant=None, policy_on=None, **kw):
    data = {"caption": caption}
    if variant:
        data["variant"] = variant
    if policy_on is not None:
        data["policy_on"] = policy_on
    return client.post("/analyze", files={"image": ("x.bin", image)}, data=data, **kw)


def test_contract_and_caption_evidence_with_spans() -> None:
    cap = "Back from the hospital, insulin again. Our new address is 12 Elm street."
    r = post(caption=cap, variant="M2")
    assert r.status_code == 200
    body = AnalyzeResponse.model_validate(r.json())
    assert body.mock is True and body.detector == "M2" and body.policy_on is True
    cats = {f.category: f for f in body.findings}
    assert {"health", "address_or_identifier"} <= set(cats)
    span = cats["health"].caption_spans[0]
    assert cap[span.start : span.end].lower() in {"hospital", "insulin"}
    assert body.action == "request_review"  # most severe rule wins (M03)
    assert cats["health"].rule_id == "M03" and cats["health"].reason


def test_variants_only_see_their_inputs() -> None:
    cap = "first day of school for my son"
    m1 = post(image=JPEG, caption=cap, variant="M1").json()
    assert all(f["evidence"] == "image" for f in m1["findings"])  # M1 ignores the caption
    m2 = post(image=JPEG, caption=cap, variant="M2").json()
    assert all(f["evidence"] == "caption" for f in m2["findings"])  # M2 ignores the image


def test_policy_off_is_model_only_baseline() -> None:
    r = post(caption="salary paid into my bank", variant="M2", policy_on="false").json()
    assert r["policy_on"] is False and r["policy_version"] == "off"
    assert all(f["rule_id"] is None and f["reason"] is None for f in r["findings"])
    assert r["action"] == "specific_warning"


def test_deterministic() -> None:
    a = post(image=JPEG, caption="church on sunday").json()
    assert a == post(image=JPEG, caption="church on sunday").json()


def test_rejects_non_image_and_bad_fields() -> None:
    assert post(image=b"%PDF-1.7 not an image").status_code == 415
    assert post(image=b"").status_code == 413
    assert post(caption="x" * (upload.MAX_CAPTION_CHARS + 1)).status_code == 422
    assert post(variant="M9").status_code == 422
    assert post(policy_on="maybe").status_code == 422
    assert client.post("/analyze", data={"caption": "no image"}).status_code == 422


def test_rejects_oversized_upload_before_parsing() -> None:
    big = PNG + b"\x00" * (upload.MAX_IMAGE_BYTES + 1)
    r = post(image=big)
    assert r.status_code == 413
    r2 = client.post(
        "/analyze", headers={"content-length": str(upload.MAX_BODY_BYTES + 1)}, content=b"x"
    )
    assert r2.status_code == 413


def test_non_ascii_content_length_is_rejected_not_500() -> None:
    from fastapi.testclient import TestClient as TC

    from ppc.api.main import app as api

    r = TC(api, raise_server_exceptions=False).post(
        "/analyze", headers={b"content-length": "\u00b2".encode("latin-1")}, content=b""
    )
    assert r.status_code == 413


def test_requires_content_length() -> None:
    def chunks():
        yield b"--b\r\n"

    r = client.post(
        "/analyze", content=chunks(), headers={"content-type": "multipart/form-data; boundary=b"}
    )
    assert r.status_code == 411


def test_large_accepted_image_never_touches_disk(monkeypatch) -> None:
    def no_disk(self):
        raise AssertionError("upload rolled over to a temporary file on disk")

    monkeypatch.setattr(tempfile.SpooledTemporaryFile, "rollover", no_disk)
    big = JPEG + b"\x00" * (4 * 1024 * 1024)
    assert post(image=big, caption="ok").status_code == 200


def test_access_log_is_emitted_and_contains_no_upload_content() -> None:
    import logging

    class Keep(logging.Handler):
        def __init__(self) -> None:
            super().__init__()
            self.lines: list[str] = []

        def emit(self, record: logging.LogRecord) -> None:
            self.lines.append(record.getMessage())

    log = logging.getLogger("ppc.access")
    keep = Keep()
    log.addHandler(keep)
    try:
        post(caption="my insulin and my address at 99 Hidden Lane")
    finally:
        log.removeHandler(keep)
    assert log.level == logging.INFO and not log.propagate
    lines = keep.lines
    assert lines, "access log line expected"
    entry = json.loads(lines[-1])
    assert set(entry) == {"method", "path", "status", "ms"}
    assert "Hidden" not in " ".join(lines)


def test_validation_errors_do_not_echo_input() -> None:
    r = client.post("/analyze?x=1", files={"image": ("x", PNG)}, data={"variant": "M9"})
    assert "M9" not in r.text


def test_openapi_documents_the_upload() -> None:
    spec = client.get("/openapi.json").json()
    props = spec["paths"]["/analyze"]["post"]["requestBody"]["content"]["multipart/form-data"][
        "schema"
    ]["properties"]
    assert set(props) == {
        "image",
        "caption",
        "variant",
        "policy_on",
        "save_history",
        "compare",
    }
    assert "AnalyzeResponse" in spec["components"]["schemas"]


@pytest.mark.parametrize("variant", ["M1", "M2", "M3", "M4"])
def test_every_variant_returns_valid_response(variant) -> None:
    r = post(image=JPEG, caption="my daughter at the mosque", variant=variant)
    assert r.status_code == 200 and AnalyzeResponse.model_validate(r.json()).detector == variant
