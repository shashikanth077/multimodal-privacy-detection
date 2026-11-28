# Reproduce

Every thesis table and figure is rebuilt from `results/` with one command. This file grows
phase by phase; each entry names the command and the Git tag it was produced at.

## Setup (Phase 0)

```bash
uv sync                      # Python 3.11 env from uv.lock
uv run pytest                # API + (later) policy tests
cd web && npm ci && npm test # front-end tests
docker compose -f docker/compose.yaml up --build   # local demo: web :8080, API :8000
```

## Tables and figures

| Thesis item | Command | Tag |
|-------------|---------|-----|
| _(added from Phase 1)_ | | |
