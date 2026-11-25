# API / worker image for the photo-analysis module (template). Build from the repository root:
#   docker build -f docker/Dockerfile -t photo-analysis:0.3.0 .
# Pin the base image by digest in CI; scan the image and attach the SBOM to the release
# (requirements/sbom-2026-10-30.cdx.json lists what the lock installs - audit P2-07).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    PHOTOANALYSIS_CONFIG=/app/config PHOTOANALYSIS_SCHEMAS=/app/schemas PHOTOANALYSIS_DATA=/data

RUN useradd --create-home --uid 10001 app
WORKDIR /app
COPY requirements/lock-2026-10-30.hashes.txt requirements/
COPY pyproject.toml README.md ./
COPY src src
COPY config config
COPY schemas schemas
COPY api api
# the versions and hashes of the lock, nothing resolved at build time (audit P2-07); then the module without deps
RUN pip install --no-cache-dir --require-hashes -r requirements/lock-2026-10-30.hashes.txt \
    && pip install --no-cache-dir --no-deps . && pip check

USER app
VOLUME ["/data"]
EXPOSE 8080
# Secrets come from the orchestrator (KMS-backed), never from the image:
#   PHOTOANALYSIS_MASTER_KEY, PHOTOANALYSIS_TOKENS (dev) / OIDC settings (production)
CMD ["photoanalysis", "serve", "--host", "0.0.0.0", "--port", "8080"]
