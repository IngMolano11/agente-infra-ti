# syntax=docker/dockerfile:1
# Imagen multi-stage sin secretos y con usuario no-root (compatible amd64 y arm64)

FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS builder

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app

COPY pyproject.toml uv.lock README.md ./
COPY src/ ./src/

RUN uv sync --frozen --no-dev

FROM python:3.12-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

RUN groupadd --system appgroup && useradd --system --gid appgroup --create-home appuser

WORKDIR /app

COPY --from=builder /app/.venv /app/.venv
COPY --chown=appuser:appgroup src/ ./src/
COPY --chown=appuser:appgroup scripts/ ./scripts/
COPY --chown=appuser:appgroup docs/prompt_sistema.md ./docs/prompt_sistema.md
COPY --chown=appuser:appgroup docs/CRITERIO_COMPARACION.md ./docs/CRITERIO_COMPARACION.md
COPY --chown=appuser:appgroup corpus/ ./corpus/
COPY --chown=appuser:appgroup eval/ ./eval/

RUN mkdir -p /app/traces && chown -R appuser:appgroup /app/traces

USER appuser

CMD ["python", "-m", "agent.channels.telegram_bot"]
