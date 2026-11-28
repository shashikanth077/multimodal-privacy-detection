# API image. Built from the repo root: docker build -f docker/api.Dockerfile .
FROM python:3.11-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY --from=ghcr.io/astral-sh/uv:0.5.11 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
COPY policy ./policy
RUN uv sync --frozen --no-dev
ARG GIT_SHA=dev
ENV PPC_GIT_SHA=${GIT_SHA} PATH="/app/.venv/bin:$PATH"
# Run as non-root; the container has no writable volume, so uploads cannot be persisted.
RUN useradd --uid 10001 --no-create-home app
USER 10001
EXPOSE 8000
HEALTHCHECK CMD python -c "import urllib.request;urllib.request.urlopen('http://localhost:8000/health')"
CMD ["uvicorn", "ppc.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
