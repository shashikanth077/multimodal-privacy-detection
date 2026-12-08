"""FastAPI app: health, version and POST /analyze (Phase 3: mock detector).

Privacy rules (CLAUDE.md, D-007, D-040): request bodies (images, captions) are never
logged, written to disk or stored. The access log line holds only method, path, status
and latency. Validation errors return a fixed message and never echo the input.
"""

import json
import logging
import time

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from ppc import __version__
from ppc.api import mock, upload
from ppc.api.schemas import AnalyzeResponse, ErrorResponse
from ppc.api.settings import get_settings

settings = get_settings()
log = logging.getLogger("ppc.access")
if not log.handlers:  # uvicorn's access log is off; this is the only request log (stdout)
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(message)s"))
    log.addHandler(_h)
    log.setLevel(logging.INFO)
    log.propagate = False

app = FastAPI(
    title="Privacy Post-Check API",
    version=__version__,
    description="Research prototype. Not a finished product. Uploads are processed in memory "
    "and never stored or logged.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.middleware("http")
async def access_log(request: Request, call_next):
    t0 = time.perf_counter()
    response = await call_next(request)
    log.info(
        json.dumps(
            {
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "ms": round((time.perf_counter() - t0) * 1000, 1),
            }
        )
    )
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, __: RequestValidationError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": "invalid request"})


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/version")
def version() -> dict[str, str]:
    return {
        "app_version": __version__,
        "git_sha": settings.git_sha,
        "environment": settings.environment,
        "policy_version": mock.load_policy().version,  # rules.yaml once Phase 4 freezes it
        "detector": settings.detector,
    }


@app.post(
    "/analyze",
    response_model=AnalyzeResponse,
    responses={
        411: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "required": ["image"],
                        "properties": {
                            "image": {"type": "string", "format": "binary"},
                            "caption": {"type": "string", "maxLength": upload.MAX_CAPTION_CHARS},
                            "variant": {
                                "type": "string",
                                "enum": list(upload.VARIANTS),
                                "default": "M4",
                            },
                            "policy_on": {"type": "boolean", "default": True},
                        },
                    }
                }
            },
        }
    },
)
async def analyze(request: Request) -> AnalyzeResponse:
    """Check one post: image + caption → action, reason and evidence."""
    up = await upload.parse(request)
    result = mock.analyze(up.image, up.caption, up.variant, up.policy_on)
    del up  # drop the only reference to the image bytes before responding
    return result
