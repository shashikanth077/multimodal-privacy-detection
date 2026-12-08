"""Runtime settings, read from environment variables only (12-factor)."""

import os
from dataclasses import dataclass, field


def _split(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


@dataclass(frozen=True)
class Settings:
    environment: str = field(default_factory=lambda: os.getenv("PPC_ENV", "local"))
    git_sha: str = field(default_factory=lambda: os.getenv("PPC_GIT_SHA", "dev"))
    detector: str = field(default_factory=lambda: os.getenv("PPC_DETECTOR", "mock"))
    cors_origins: list[str] = field(
        default_factory=lambda: _split(os.getenv("PPC_CORS_ORIGINS", "http://localhost:5173"))
    )


def get_settings() -> Settings:
    return Settings()
