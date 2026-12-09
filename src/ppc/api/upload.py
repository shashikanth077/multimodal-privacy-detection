"""Safe parsing of the /analyze upload (Phase 3, D-040, D-042).

Privacy and robustness rules:
- the request must declare Content-Length; above the limit it is rejected (413) before a
  single byte is parsed, so oversized bodies are never buffered;
- Starlette spools uploaded files to a temporary file on disk above `spool_max_size`
  (default 1 MiB). It is raised above the upload limit, so an accepted image stays in memory;
  a test makes any disk rollover fail;
- the image type is checked from its magic bytes (JPEG, PNG, WebP), not from the filename;
- nothing from the upload is logged, stored or returned except derived findings.
"""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import HTTPException, Request
from starlette.formparsers import MultiPartParser

MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_BODY_BYTES = MAX_IMAGE_BYTES + 64 * 1024  # image + caption + multipart overhead
MAX_CAPTION_CHARS = 2200  # Instagram's caption limit
VARIANTS = ("M1", "M2", "M3", "M4")

# Keep every accepted upload in memory (never a temp file on disk).
MultiPartParser.spool_max_size = MAX_BODY_BYTES


@dataclass(frozen=True)
class Upload:
    image: bytes
    image_type: str
    caption: str
    variant: str
    policy_on: bool
    save_history: bool = False
    compare: bool = False


def sniff_image_type(data: bytes) -> str | None:
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


async def parse(request: Request) -> Upload:
    length = request.headers.get("content-length")
    if length is None:
        raise HTTPException(411, "Content-Length is required")
    if not (length.isascii() and length.isdigit()) or int(length) > MAX_BODY_BYTES:
        raise HTTPException(413, f"upload larger than {MAX_IMAGE_BYTES // (1024 * 1024)} MB")
    async with request.form(max_files=1, max_fields=6, max_part_size=16 * 1024) as form:
        file = form.get("image")
        if file is None or isinstance(file, str):
            raise HTTPException(422, "image is required")
        data = await file.read()
        caption = form.get("caption") or ""
        variant = form.get("variant") or "M4"
        policy_raw = (form.get("policy_on") or "true").lower()
        save_raw = (form.get("save_history") or "false").lower()
        compare_raw = (form.get("compare") or "false").lower()
    if not isinstance(caption, str) or len(caption) > MAX_CAPTION_CHARS:
        raise HTTPException(422, f"caption must be text of at most {MAX_CAPTION_CHARS} characters")
    if len(data) == 0 or len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(413, f"image must be 1 byte to {MAX_IMAGE_BYTES // (1024 * 1024)} MB")
    image_type = sniff_image_type(data)
    if image_type is None:
        raise HTTPException(415, "image must be JPEG, PNG or WebP")
    if variant not in VARIANTS:
        raise HTTPException(422, f"variant must be one of {', '.join(VARIANTS)}")
    if policy_raw not in ("true", "false"):
        raise HTTPException(422, "policy_on must be true or false")
    if save_raw not in ("true", "false"):
        raise HTTPException(422, "save_history must be true or false")
    if compare_raw not in ("true", "false"):
        raise HTTPException(422, "compare must be true or false")
    return Upload(
        data,
        image_type,
        caption,
        str(variant),
        policy_raw == "true",
        save_raw == "true",
        compare_raw == "true",
    )
