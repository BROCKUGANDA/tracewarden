# API service (FastAPI, uv). Build context is the repository root.
#   docker build -f infrastructure/docker/api.Dockerfile -t tracewarden/api .
FROM python:3.13-slim AS base
# uv installed from PyPI: ghcr.io anonymous pulls are denied on some hosts.
RUN pip install --no-cache-dir "uv>=0.9,<1"
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1

# Dependencies first for layer caching.
COPY packages/python/tracewarden-core/pyproject.toml packages/python/tracewarden-core/
COPY packages/python/tracewarden-core/src packages/python/tracewarden-core/src
COPY services/api/pyproject.toml services/api/
COPY services/api/README.md services/api/
COPY services/api/uv.lock services/api/uv.lock
# The postgres extra installs psycopg 3, required by the prod DATABASE_URL.
RUN uv sync --project services/api --no-dev --extra postgres --extra gamma --frozen

COPY services/api services/api
RUN uv pip install --system -e packages/python/tracewarden-core -e services/api

EXPOSE 8000
# Run through the synced venv (services/api/.venv): it carries the postgres
# extra (psycopg 3); the system interpreter does not.
CMD ["uv", "run", "--project", "services/api", "uvicorn", "tracewarden_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
RUN groupadd -r app && useradd -r -g app app && chown -R app:app /app
USER app
