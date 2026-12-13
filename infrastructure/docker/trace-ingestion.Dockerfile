# Trace ingestion service (FastAPI, uv). Build context is the repository root.
#   docker build -f infrastructure/docker/trace-ingestion.Dockerfile -t tracewarden/trace-ingestion:0.1.0 .
FROM python:3.13-slim

RUN pip install --no-cache-dir "uv>=0.9,<1"
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

COPY packages/python/tracewarden-core/pyproject.toml packages/python/tracewarden-core/
COPY packages/python/tracewarden-core/src packages/python/tracewarden-core/src
COPY services/trace-ingestion/pyproject.toml services/trace-ingestion/
COPY services/trace-ingestion/README.md services/trace-ingestion/
COPY services/trace-ingestion/uv.lock services/trace-ingestion/uv.lock
COPY services/trace-ingestion/src services/trace-ingestion/src

RUN uv sync --project services/trace-ingestion --no-dev --frozen

RUN groupadd --gid 10001 app && useradd --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app \
    && mkdir -p /data \
    && chown -R app:app /app /data

USER app
EXPOSE 8095
CMD ["/app/services/trace-ingestion/.venv/bin/python", "-m", "tracewarden_ingestion"]