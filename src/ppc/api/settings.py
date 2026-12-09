"""Runtime settings, read from environment variables only (12-factor).

Serving (D-050): PPC_MODEL names a model bundle (e.g. interim-m1-clip-b32-v0.1) fetched from
PPC_MODEL_BLOB_URL with the managed identity, or read from PPC_MODEL_DIR locally. Without a
model, the API answers with the Phase 3 mock (every response says mock: true).
PPC_POLICY_FILE selects the policy applied by the engine (repo-relative).
PPC_HISTORY_DB is the SQLite file of the metadata-only history (D-065); unset = history off.
PPC_HISTORY_DAYS is its retention in days (default 30).
"""

import os
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]


def _split(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


@dataclass(frozen=True)
class Settings:
    environment: str = field(default_factory=lambda: _env("PPC_ENV", "local"))
    git_sha: str = field(default_factory=lambda: _env("PPC_GIT_SHA", "dev"))
    cors_origins: list[str] = field(
        default_factory=lambda: _split(os.getenv("PPC_CORS_ORIGINS", "http://localhost:5173"))
    )
    model: str = field(default_factory=lambda: _env("PPC_MODEL"))
    model_dir: str = field(default_factory=lambda: _env("PPC_MODEL_DIR"))
    model_blob_url: str = field(default_factory=lambda: _env("PPC_MODEL_BLOB_URL"))
    model_cache: str = field(default_factory=lambda: _env("PPC_MODEL_CACHE", "/tmp/ppc-models"))
    policy_file: str = field(
        default_factory=lambda: _env("PPC_POLICY_FILE", "policy/rules.mock.yaml")
    )
    history_db: str = field(default_factory=lambda: _env("PPC_HISTORY_DB"))
    history_days: int = field(default_factory=lambda: int(_env("PPC_HISTORY_DAYS", "30")))

    @property
    def policy_path(self) -> Path:
        p = Path(self.policy_file)
        return p if p.is_absolute() else REPO / p


def get_settings() -> Settings:
    return Settings()
