# syntax=docker/dockerfile:1
# Polica container image. Build from the repository root:
#   docker build -f docker/Dockerfile -t polica .

# Pinned by digest, so that a changed tag cannot slip in; Dependabot updates both.
ARG PYTHON_IMAGE=python:3.15-slim-trixie@sha256:614f36057c9e5cc2d5e0f537d9e6986170e27bc010d05aefe969ab3e11da9f5f
ARG NODE_IMAGE=node:26-trixie-slim@sha256:a74d637856659a6f5bb7e8e815a0c9c0be1901711ae0d0279c1e8a53e8d0c27e

# --- Python dependencies -----------------------------------------------------
FROM ${PYTHON_IMAGE} AS python-deps
# uv is needed only in this build stage; it never reaches the runtime image.
RUN pip install --no-cache-dir --root-user-action=ignore uv==0.13.15
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /src
COPY backend/pyproject.toml backend/uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-install-project

# --- OpenAPI schema (input for the typed frontend client) -------------------
FROM python-deps AS openapi
ENV PATH=/opt/venv/bin:$PATH
COPY backend/alembic.ini ./
COPY backend/polica ./polica
RUN python -m polica.openapi /openapi.json

# --- Frontend (static SPA) ---------------------------------------------------
FROM ${NODE_IMAGE} AS frontend
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json frontend/.npmrc ./
RUN --mount=type=cache,target=/root/.npm \
    npm ci --ignore-scripts --no-audit --no-fund
COPY frontend/ ./
COPY --from=openapi /openapi.json src/lib/api/openapi.json
RUN npm run api:types && npm run build

# --- Runtime -----------------------------------------------------------------
FROM ${PYTHON_IMAGE} AS runtime

# No shell access is needed at runtime, but keep the base image tools for
# debugging with `docker exec`. The app runs as an unprivileged user; with
# bind mounts, run the container as the owner of the host directories
# (`user:` in compose).
#
# Security fixes released after the base image was built are installed here,
# and pip (with its bundled packages) is removed: the app runs from /opt/venv
# and never installs anything at runtime.
#
# Tesseract reads text on photos of pages (notes, OCR) in the UI languages.
RUN apt-get update \
 && apt-get upgrade -y --no-install-recommends \
 && apt-get install -y --no-install-recommends \
      tesseract-ocr tesseract-ocr-slk tesseract-ocr-ces tesseract-ocr-eng \
      tesseract-ocr-deu tesseract-ocr-spa \
 && rm -rf /var/lib/apt/lists/* /var/cache/apt/*
RUN rm -rf /usr/local/lib/python3*/site-packages/pip \
           /usr/local/lib/python3*/site-packages/pip-*.dist-info \
           /usr/local/lib/python3*/site-packages/setuptools \
           /usr/local/lib/python3*/site-packages/setuptools-*.dist-info \
           /usr/local/lib/python3*/site-packages/wheel \
           /usr/local/lib/python3*/site-packages/wheel-*.dist-info \
           /usr/local/bin/pip /usr/local/bin/pip3* \
 && useradd --system --uid 10001 --user-group --home-dir /app --no-create-home polica \
 && mkdir -p /data /library /backups /dropin \
 && chown polica:polica /data /library /backups /dropin

COPY --from=python-deps /opt/venv /opt/venv
WORKDIR /app
COPY backend/alembic.ini ./
COPY backend/polica ./polica
COPY changelog ./changelog
COPY --from=frontend /src/frontend/build ./static

# Declared late: every version would otherwise rebuild the layers above.
ARG POLICA_VERSION=dev
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    POLICA_VERSION=${POLICA_VERSION} \
    POLICA_PORT=8080 \
    POLICA_STATIC_DIR=/app/static

USER polica
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD ["python", "-c", "import os,sys,urllib.request as r; sys.exit(0 if r.urlopen('http://127.0.0.1:'+os.environ.get('POLICA_PORT','8080')+'/api/v1/health', timeout=4).status == 200 else 1)"]
CMD ["python", "-m", "polica"]
