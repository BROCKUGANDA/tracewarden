# Miner runtime: runs the Bittensor miner neuron that serves challenges.
# Build context is the repository root.
#   docker build -f infrastructure/docker/miner.Dockerfile -t tracewarden/miner .
FROM python:3.13-slim AS base
# uv installed from PyPI: ghcr.io anonymous pulls are denied on some hosts.
RUN pip install --no-cache-dir "uv>=0.9,<1"
WORKDIR /app
ENV PYTHONUNBUFFERED=1 UV_LINK_MODE=copy

COPY packages/python/tracewarden-core packages/python/tracewarden-core
COPY services/miner-runtime/pyproject.toml services/miner-runtime/
COPY services/miner-runtime/uv.lock services/miner-runtime/uv.lock
RUN uv sync --project services/miner-runtime --no-dev --frozen --extra axon

COPY services/miner-runtime services/miner-runtime
RUN uv pip install --system -e packages/python/tracewarden-core -e services/miner-runtime

# Miner wallet/hotkey and chain endpoint come from the environment at runtime;
# never bake keys into the image.
ENV TRACEWARDEN_ROLE=miner
ENTRYPOINT ["python", "-m", "tracewarden_miner"]
RUN groupadd -r app && useradd -r -g app app && chown -R app:app /app
USER app
