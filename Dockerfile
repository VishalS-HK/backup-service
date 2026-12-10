# syntax=docker/dockerfile:1

# ---- build: turn the project into a wheel ----
FROM python:3.12-slim AS build
WORKDIR /src
COPY pyproject.toml ./
COPY backup_service ./backup_service
RUN pip wheel --no-cache-dir --wheel-dir /wheels .

# ---- runtime: just the installed package, no build tools or sources ----
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SOURCE_DIR=/data \
    TOKEN_PATH=/secrets/token.json \
    CREDENTIALS_PATH=/secrets/credentials.json

RUN --mount=type=bind,from=build,source=/wheels,target=/wheels \
    pip install --no-cache-dir /wheels/*.whl \
 && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app

# /data = folder to back up (mounted read-only), /secrets = token.json (a k8s Secret).
# Neither is baked into the image.
VOLUME ["/data", "/secrets"]
USER 10001
WORKDIR /tmp

ENTRYPOINT ["backup-service"]
CMD ["backup"]
