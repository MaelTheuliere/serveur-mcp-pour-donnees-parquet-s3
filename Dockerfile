# Multi-stage: the builder installs the dependencies, the runtime keeps only the result.

# ---- Build stage ----------------------------------------------------------------------------------
FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy

WORKDIR /app

COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /uvx /bin/

# Dependencies before source: a code edit must not invalidate the layer that installs them.
COPY pyproject.toml uv.lock /app/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --no-dev --no-install-project --locked

COPY src/ /app/src/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --no-dev --locked --no-editable

# ---- Runtime stage --------------------------------------------------------------------------------
FROM python:3.12-slim

ARG APP_VERSION=dev

LABEL org.opencontainers.image.title="mcp-annuaire" \
      org.opencontainers.image.description="Serveur MCP non officiel pour un annuaire statistique (parquet)" \
      org.opencontainers.image.version="${APP_VERSION}"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:${PATH}"

WORKDIR /app

RUN groupadd --gid 1000 app \
 && useradd --uid 1000 --gid 1000 --create-home --shell /usr/sbin/nologin app

COPY --from=builder --chown=app:app /app/.venv /app/.venv

USER 1000

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=3s --start-period=30s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"MCP_PORT\", 8000)}/health', timeout=2)"

CMD ["python", "-m", "mcpannuaire.server"]
