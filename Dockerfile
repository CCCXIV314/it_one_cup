# syntax=docker/dockerfile:1
FROM python:3.13-slim AS base

# Install minimal system deps
RUN apt-get update \
 && apt-get install -y --no-install-recommends build-essential ca-certificates curl gcc libpq-dev \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy project manifest early for caching
COPY pyproject.toml uv.lock* README.md /app/

# Bring uv tool into the image from Astral's image (faster + deterministic)
# Use a recent uv image tag; adjust if you pin a different version
FROM ghcr.io/astral-sh/uv:latest AS uvbin

FROM base AS build
# copy uv binaries
COPY --from=uvbin /uv /uvx /bin/

# Optional environment tweaks recommended by uv docs
ENV UV_COMPILE_BYTECODE=1
ENV UV_LINK_MODE=copy
# Install system-wide (so uv will install packages into system python instead of creating .venv)
ENV UV_PROJECT_ENVIRONMENT=system

# Sync/install dependencies (non-editable) using uv.
# --no-editable: install project non-editable (production)
# --frozen: fail if lockfile inconsistent
RUN --mount=type=cache,target=/root/.cache/pip \
    uv sync --no-editable --frozen

# Copy app source
COPY . /app

# Expose port
EXPOSE 8000

# Production run: uv run will execute command in the environment defined by uv.
# Using uv ensures the installed deps from pyproject are available.
CMD ["uv", "run", "--no-editable", "--", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4"]