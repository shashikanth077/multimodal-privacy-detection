# API image. Built from the repo root: docker build -f docker/api.Dockerfile .
FROM python:3.11-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY --from=ghcr.io/astral-sh/uv:0.5.11 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
COPY policy ./policy
# Committed result reports only (served read-only by GET /results and GET /datasets).
COPY results ./results
# Freeze records (hashes only) so /datasets can say whether labels-v1 is frozen.
COPY data/frozen ./data/frozen
# The label-mapping table (no data, D-096) so /datasets can show interim → thesis categories.
COPY data/label_mapping.csv ./data/label_mapping.csv
RUN uv sync --frozen --no-dev
ARG GIT_SHA=dev
ENV PPC_GIT_SHA=${GIT_SHA} PATH="/app/.venv/bin:$PATH"
# Run as non-root; uploads are never written anywhere. The only file the API may write is the
# metadata-only history database at PPC_HISTORY_DB (D-065), when that is set.
RUN useradd --uid 10001 --no-create-home app && mkdir /history && chown 10001 /history
USER 10001
EXPOSE 8000
HEALTHCHECK CMD python -c "import urllib.request;urllib.request.urlopen('http://localhost:8000/health')"
CMD ["uvicorn", "ppc.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
