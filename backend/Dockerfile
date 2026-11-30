# syntax=docker/dockerfile:1.7
# CodeSentinel backend image: API, worker and beat.
# Base image pinned by digest for reproducible builds (ADR-0008).
ARG PYTHON_IMAGE=python:3.13-slim@sha256:7249d5587b78209a006dc4a3b5340678f84ea729239193aa559962cd8c1fce50
ARG GO_IMAGE=golang:1.27-alpine@sha256:70bd7ddea8b6cbe5d6943cde279d6b67feb10cc924fb9100d1d8757c1575b280

# --- build stage: resolve locked dependencies into a virtualenv -------------
FROM ${PYTHON_IMAGE} AS build
COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /src
COPY pyproject.toml uv.lock ./
# Runtime dependencies plus the scanner tools (Bandit, Ruff), all from uv.lock.
RUN uv sync --locked --no-default-groups --group scanners --no-install-project

# --- gitleaks: upstream source with patched, checksum-locked dependencies ---
FROM ${GO_IMAGE} AS gitleaks
ARG GITLEAKS_VERSION=8.30.1
WORKDIR /src
COPY scanner-build/gitleaks/go.mod scanner-build/gitleaks/go.sum ./
ENV CGO_ENABLED=0 GOTOOLCHAIN=local
RUN go build -mod=readonly -trimpath -ldflags="-s -w -X=github.com/zricethezav/gitleaks/v8/version.Version=${GITLEAKS_VERSION}" -o /usr/local/bin/gitleaks github.com/zricethezav/gitleaks/v8
RUN test "$(/usr/local/bin/gitleaks version)" = "${GITLEAKS_VERSION}"

# --- osv-scanner and syft: pinned releases, verified against published SHA-256 --
FROM ${PYTHON_IMAGE} AS depscanners
ARG OSV_SCANNER_VERSION=2.7.1
ARG SYFT_VERSION=1.57.2
ADD --checksum=sha256:fb7dab19a8bd9bbe5c3189f09d4b7ee1820c9553a23bac202648a56efd2f6ee8 \
    https://github.com/google/osv-scanner/releases/download/v${OSV_SCANNER_VERSION}/osv-scanner_linux_amd64 \
    /usr/local/bin/osv-scanner
ADD --checksum=sha256:ad92bd3ec1b94a3df01d4d0aec199afa9c42b72e86da436ff5f837914d32706b \
    https://github.com/anchore/syft/releases/download/v${SYFT_VERSION}/syft_${SYFT_VERSION}_linux_amd64.tar.gz \
    /tmp/syft.tar.gz
RUN tar -xzf /tmp/syft.tar.gz -C /usr/local/bin syft \
 && chmod 0755 /usr/local/bin/osv-scanner /usr/local/bin/syft \
 && /usr/local/bin/osv-scanner --version \
 && /usr/local/bin/syft version

# --- runtime stage ------------------------------------------------------------
FROM ${PYTHON_IMAGE} AS runtime
ENV PATH="/opt/venv/bin:${PATH}" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
# Apply DSA-6657-1 until the pinned Python base contains it.
RUN apt-get update \
 && apt-get install -y --no-install-recommends --only-upgrade libzstd1 \
 && rm -rf /var/lib/apt/lists/*
# Python dependencies come from the locked virtualenv.
RUN python -m pip uninstall --yes pip && rm -r /usr/local/lib/python3.13/ensurepip
RUN groupadd --system --gid 10001 app \
 && useradd --system --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app \
 && mkdir /workspaces /results /osvdb \
 && chown app:app /workspaces /results /osvdb \
 && chmod 0700 /workspaces /results /osvdb
COPY --from=build /opt/venv /opt/venv
COPY --from=gitleaks /usr/local/bin/gitleaks /usr/local/bin/gitleaks
COPY --from=depscanners /usr/local/bin/osv-scanner /usr/local/bin/syft /usr/local/bin/
WORKDIR /app
COPY --chown=root:root alembic.ini ./
COPY --chown=root:root migrations ./migrations
COPY --chown=root:root app ./app
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
  CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=2).status == 200 else 1)"]
# Trusted proxy addresses come from FORWARDED_ALLOW_IPS (default 127.0.0.1).
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
