"""FastAPI app: health, version, policy, POST /analyze (mock or a model bundle, D-050),
POST /policy/simulate, GET /results, GET /datasets and the metadata-only /history (D-065).

Privacy rules (CLAUDE.md, D-007, D-040): request bodies (images, captions) are never
logged, written to disk or stored; /history keeps only the metadata listed in ppc.api.history
(never the image, the caption or a hash of either), and only when the request opts in.
The access log line holds only method, path, status
and latency. Validation errors return a fixed message and never echo the input. Every
response carries `Cache-Control: no-store`, so no browser or proxy keeps a result (D-063).
"""

import json
import logging
import time
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ValidationError

from ppc import __version__
from ppc.api import reports, upload
from ppc.api.categories import category_results
from ppc.api.history import History, HistoryItem, HistoryPage, HistoryStatus, client_key
from ppc.api.schemas import Action, AnalyzeResponse, CategoryResult, ErrorResponse, Variant
from ppc.api.service import Service
from ppc.api.settings import Settings, get_settings
from ppc.policy.engine import CategoryScore, Decision, decide
from ppc.policy.schema import Policy


class SimulateRequest(BaseModel):
    """A policy (as in policy/rules.*.yaml) and scores to try it on. Nothing is stored."""

    policy: dict[str, Any] = Field(description="a policy document; validated by the schema")
    scores: list[CategoryScore] = Field(max_length=64)
    policy_on: bool = True


class SimulateResponse(BaseModel):
    decision: Decision
    categories: list[CategoryResult]


class PolicyError(BaseModel):
    detail: str
    errors: list[dict[str, Any]]


log = logging.getLogger("ppc.access")
if not log.handlers:  # uvicorn's access log is off; this is the only request log (stdout)
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(message)s"))
    log.addHandler(_h)
    log.setLevel(logging.INFO)
    log.propagate = False


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the API. Loads (and verifies) the model bundle before serving, if configured."""
    settings = settings or get_settings()
    service = Service(settings)
    history = History(settings.history_db, settings.history_days)

    app = FastAPI(
        title="Privacy Post-Check API",
        version=__version__,
        description="Research prototype. Not a finished product. Uploads are processed in memory "
        "and never stored or logged.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def access_log(request: Request, call_next):
        t0 = time.perf_counter()
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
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
    def version() -> dict:
        return {
            "app_version": __version__,
            "git_sha": settings.git_sha,
            "environment": settings.environment,
            "policy_version": service.policy_version,
            "detector": "model" if service.model else "mock",
            "model": service.model,
            "variants": service.variants,
            "history": history.enabled,
        }

    @app.get("/policy", response_model=Policy)
    def policy() -> Policy:
        """The written policy /analyze applies now: rules, thresholds, reasons, sources (D-062)."""
        return service.served_policy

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
                                "caption": {
                                    "type": "string",
                                    "maxLength": upload.MAX_CAPTION_CHARS,
                                },
                                "variant": {
                                    "type": "string",
                                    "enum": list(upload.VARIANTS),
                                    "default": "M4",
                                },
                                "policy_on": {"type": "boolean", "default": True},
                                "compare": {
                                    "type": "boolean",
                                    "default": False,
                                    "description": "also return image-only, caption-only and "
                                    "combined views of the same upload (D-072)",
                                },
                                "save_history": {
                                    "type": "boolean",
                                    "default": False,
                                    "description": "keep metadata only in /history (D-065); "
                                    "needs the X-PPC-Client header",
                                },
                            },
                        }
                    }
                },
            }
        },
    )
    async def analyze(request: Request) -> AnalyzeResponse:
        """Check one post: image + caption → action, reason, evidence and every category."""
        up = await upload.parse(request)
        save = up.save_history
        result = service.analyze(up)
        if up.compare:
            result.comparison = service.compare(up, result)
        del up  # drop the only reference to the image bytes before responding
        client = client_key(request) if save and history.enabled else None
        if client:  # opt-in, history on, browser key present; otherwise nothing is kept
            result.analysis_id = history.save(client, result)
        return result

    @app.post(
        "/policy/simulate",
        response_model=SimulateResponse,
        responses={422: {"model": PolicyError}},
    )
    def simulate(req: SimulateRequest) -> SimulateResponse | JSONResponse:
        """Apply a draft policy to given scores with the real engine (sandbox; stores nothing)."""
        try:
            pol = Policy.model_validate(req.policy)
        except ValidationError as e:
            errs = [
                {"loc": [str(x) for x in err["loc"]], "msg": err["msg"]}
                for err in e.errors(include_input=False, include_url=False)
            ]
            return JSONResponse(
                status_code=422, content={"detail": "invalid policy", "errors": errs}
            )
        try:
            d = decide(pol, req.scores, req.policy_on)
        except ValueError as e:
            err = {"loc": ["scores"], "msg": str(e)}
            return JSONResponse(
                status_code=422, content={"detail": "invalid scores", "errors": [err]}
            )
        return SimulateResponse(decision=d, categories=category_results(pol, req.scores, d))

    @app.get("/results")
    def results() -> dict[str, Any]:
        """Committed results only (rule 5): the served model card and Phase 5 runs, or why not."""
        meta = service.detector.meta if service.detector else None
        return reports.results(meta)

    @app.get("/datasets")
    def datasets() -> dict[str, Any]:
        """Dataset facts from the committed Phase 1 load reports (no images, no item ids)."""
        return reports.datasets()

    @app.get("/history/status", response_model=HistoryStatus)
    def history_status() -> HistoryStatus:
        return history.status()

    @app.get("/history", response_model=HistoryPage)
    def history_list(
        request: Request,
        q: str = Query("", max_length=64),
        action: Action | None = None,
        detector: Variant | None = None,
        limit: int = Query(20, ge=1, le=100),
        offset: int = Query(0, ge=0),
    ) -> HistoryPage:
        """This browser's saved analyses (metadata only), newest first."""
        client = history.require(request)
        return history.page(client, q, action, detector, limit, offset)

    @app.get("/history/{item_id}", response_model=HistoryItem)
    def history_get(request: Request, item_id: str) -> HistoryItem:
        return history.get(history.require(request), item_id)

    @app.delete("/history/{item_id}")
    def history_delete(request: Request, item_id: str) -> dict[str, int]:
        n = history.delete(history.require(request), item_id)
        if n == 0:
            raise HTTPException(404, "no such history entry")
        return {"deleted": n}

    @app.delete("/history")
    def history_clear(request: Request) -> dict[str, int]:
        return {"deleted": history.delete(history.require(request))}

    app.state.service = service
    app.state.history = history
    return app


app = create_app()
