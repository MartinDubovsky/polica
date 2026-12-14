# syntax=docker/dockerfile:1
# Polica container image. Build from the repository root:
#   docker build -f docker/Dockerfile -t polica .

ARG PYTHON_IMAGE=python:3.13-slim-bookworm

# --- Python dependencies -----------------------------------------------------
FROM ${PYTHON_IMAGE} AS python-deps
# uv is needed only in this build stage; it never reaches the runtime image.
RUN pip install --no-cache-dir --root-user-action=ignore uv==0.11.32
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /src
COPY backend/pyproject.toml backend/uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-install-project

# --- Runtime -----------------------------------------------------------------
FROM ${PYTHON_IMAGE} AS runtime
ARG POLICA_VERSION=dev

# No shell access is needed at runtime, but keep the base image tools for
# debugging with `docker exec`. The app runs as an unprivileged user; with
# bind mounts, run the container as the owner of the host directories
# (`user:` in compose).
RUN useradd --system --uid 10001 --user-group --home-dir /app --no-create-home polica \
 && mkdir -p /data /library /backups /dropin \
 && chown polica:polica /data /library /backups /dropin

COPY --from=python-deps /opt/venv /opt/venv
WORKDIR /app
COPY backend/alembic.ini ./
COPY backend/polica ./polica
COPY changelog ./changelog

ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    POLICA_VERSION=${POLICA_VERSION}

USER polica
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=4).status == 200 else 1)"]
CMD ["python", "-m", "polica"]
