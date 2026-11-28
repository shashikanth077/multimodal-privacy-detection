"""FastAPI app. Phase 0: walking skeleton (health + version only).

Privacy rule that holds from day one: request bodies (images, captions) are never
logged or written to disk. Only status codes and latencies are logged.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from ppc import __version__
from ppc.api.settings import get_settings

settings = get_settings()

app = FastAPI(
    title="Privacy Post-Check API",
    version=__version__,
    description="Research prototype. Not a finished product.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/version")
def version() -> dict[str, str]:
    return {
        "app_version": __version__,
        "git_sha": settings.git_sha,
        "environment": settings.environment,
        "policy_version": "none",  # set in Phase 4 from policy/rules.yaml
    }
