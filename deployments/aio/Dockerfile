# Copyright (c) 2026-present Doscom (Dinus Open Source Community) and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.
#
# DFlow All-In-One (AIO) image — bundles all application processes (Caddy gateway
# with web & admin SPAs, Django API with boot migrations, Celery worker+beat,
# Space SSR, and Live collab) into a single container using external PostgreSQL,
# Valkey/Redis, and S3-compatible object storage.

ARG IMAGE_REGISTRY=ghcr.io/dinus-open-source-community
ARG DFLOW_VERSION=latest

FROM node:22-alpine AS node
FROM ${IMAGE_REGISTRY}/d-flow-web:${DFLOW_VERSION} AS web-img
FROM ${IMAGE_REGISTRY}/d-flow-api:${DFLOW_VERSION} AS backend-img
FROM ${IMAGE_REGISTRY}/d-flow-space:${DFLOW_VERSION} AS space-img
FROM ${IMAGE_REGISTRY}/d-flow-live:${DFLOW_VERSION} AS live-img

FROM python:3.12.12-alpine AS runner

WORKDIR /app

ENV GRPC_DEFAULT_SSL_ROOTS_FILE_PATH=/etc/ssl/certs/ca-certificates.crt

ARG APK_SECURITY_PATCH=2026-11-23
RUN echo "apk-security-patch ${APK_SECURITY_PATCH}" && \
    apk update && apk upgrade --no-cache --available && \
    apk add --no-cache \
      "libstdc++" \
      "libgcc" \
      "libpq" \
      "libxslt" \
      "xmlsec" \
      "nss-tools" \
      "bash" \
      "curl"

# Copy Node.js runtime without npm/npx (avoids bundled npm CLI CVEs)
COPY --from=node /usr/local/lib /usr/local/lib
COPY --from=node /usr/local/include /usr/local/include
COPY --from=node /usr/local/bin /usr/local/bin
RUN rm -rf /usr/local/lib/node_modules/npm /usr/local/bin/npm /usr/local/bin/npx

# Copy static web + admin SPAs and hardened Caddy binary from the merged gateway image
COPY --from=web-img /usr/bin/caddy /usr/bin/caddy
COPY --from=web-img /usr/share/caddy/html /usr/share/caddy/html

# Copy SSR space and realtime live runtimes
COPY --from=space-img /app /app/space
COPY --from=live-img /app /app/live

# Copy backend code and installed Python packages
COPY --from=backend-img /code /app/backend
COPY --from=backend-img /usr/local/lib/python3.12/site-packages/ /usr/local/lib/python3.12/site-packages/
COPY --from=backend-img /usr/local/bin/ /usr/local/bin/

RUN pip install --no-cache-dir supervisor && \
    rm -rf /usr/local/lib/python3.12/site-packages/pip \
           /usr/local/lib/python3.12/site-packages/pip-*.dist-info \
           /usr/local/bin/pip /usr/local/bin/pip3 /usr/local/bin/pip3.12 && \
    mkdir -p /etc/supervisor/conf.d /app/proxy /app/logs/access /app/logs/error /app/uploads

COPY deployments/aio/Caddyfile /app/proxy/Caddyfile
COPY deployments/aio/supervisor.conf /etc/supervisor/conf.d/supervisor.conf
COPY deployments/aio/start.sh /app/start.sh
RUN chmod +x /app/start.sh

VOLUME ["/app/logs", "/app/uploads"]

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD curl -fsS http://127.0.0.1:2080/healthz >/dev/null || exit 1

EXPOSE 80 443

CMD ["/app/start.sh"]
