# Validator runtime: scores miner responses and sets chain weights.
# Build context is the repository root.
#   docker build -f infrastructure/docker/validator.Dockerfile -t tracewarden/validator .
FROM python:3.13-slim AS base
# uv installed from PyPI: ghcr.io anonymous pulls are denied on some hosts.
RUN pip install --no-cache-dir "uv>=0.9,<1"
WORKDIR /app
ENV PYTHONUNBUFFERED=1 UV_LINK_MODE=copy

COPY packages/python/tracewarden-core packages/python/tracewarden-core
COPY services/validator-runtime/pyproject.toml services/validator-runtime/
COPY services/validator-runtime/uv.lock services/validator-runtime/uv.lock
RUN uv sync --project services/validator-runtime --no-dev --frozen

COPY services/validator-runtime services/validator-runtime
RUN uv pip install --system -e packages/python/tracewarden-core -e services/validator-runtime

# Validator wallet/hotkey and chain endpoint come from the environment at
# runtime; never bake keys into the image.
ENV TRACEWARDEN_ROLE=validator
ENTRYPOINT ["python", "-m", "tracewarden_validator", "--loop"]
RUN groupadd -r app && useradd -r -g app app && chown -R app:app /app
USER app
