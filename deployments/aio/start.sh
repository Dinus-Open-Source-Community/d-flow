#!/usr/bin/env bash
# Copyright (c) 2026-present Doscom (Dinus Open Source Community) and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# DFlow All-In-One startup script.
# Reads environment variables directly (all `-e` flags take effect without file mutation),
# validates required configuration and secrets, derives defaults, and starts supervisord.

set -euo pipefail

# Backward-compatibility bridge for legacy DOMAIN_NAME / APP_PROTOCOL inputs
if [ -z "${APP_URL:-}" ] && [ -z "${WEB_URL:-}" ] && [ -n "${DOMAIN_NAME:-}" ]; then
    APP_URL="${APP_PROTOCOL:-http}://${DOMAIN_NAME}"
fi
export APP_URL="${APP_URL:-${WEB_URL:-}}"
export WEB_URL="${WEB_URL:-${APP_URL}}"

export STORAGE_MODE="${STORAGE_MODE:-s3}"

required_vars=(
    "APP_URL"
    "DATABASE_URL"
    "REDIS_URL"
    "SECRET_KEY"
    "LIVE_SERVER_SECRET_KEY"
)
if [ "$STORAGE_MODE" != "local-fs" ]; then
    required_vars+=(
        "AWS_ACCESS_KEY_ID"
        "AWS_SECRET_ACCESS_KEY"
        "AWS_S3_BUCKET_NAME"
    )
fi

missing=()
for var in "${required_vars[@]}"; do
    if [ -z "${!var:-}" ]; then
        echo "ERROR: Required environment variable '$var' is not set." >&2
        missing+=("$var")
    fi
done

if [ ${#missing[@]} -gt 0 ]; then
    echo "Set the missing variables and restart the container." >&2
    exit 1
fi

insecure_placeholders=(
    "60gp0byfz2dvffa45cxl20p1scy9xbpf6d8c5y0geejgkyp1b5"
    "htbqvBJAgpm9bzvf3r4urJer0ENReatceh"
    "change-this-key-on-deployment"
)

for secret_var in "SECRET_KEY" "LIVE_SERVER_SECRET_KEY"; do
    secret_val="${!secret_var}"
    for placeholder in "${insecure_placeholders[@]}"; do
        if [ "$secret_val" = "$placeholder" ]; then
            echo "ERROR: '$secret_var' is set to a known insecure placeholder value." >&2
            echo "Generate a unique value with: openssl rand -hex 32" >&2
            exit 1
        fi
    done
done

# Derived defaults (never overwrite explicitly provided `-e` values)
export DEBUG="${DEBUG:-0}"
export GUNICORN_WORKERS="${GUNICORN_WORKERS:-2}"
if [ "$STORAGE_MODE" = "local-fs" ]; then
    export USE_MINIO="0"
    export LOCAL_STORAGE_ROOT="${LOCAL_STORAGE_ROOT:-/app/uploads}"
    mkdir -p "$LOCAL_STORAGE_ROOT"
else
    export USE_MINIO="${USE_MINIO:-0}"
    export AWS_REGION="${AWS_REGION:-us-east-1}"
    export AWS_S3_ENDPOINT_URL="${AWS_S3_ENDPOINT_URL:-https://s3.${AWS_REGION}.amazonaws.com}"
fi
export FILE_SIZE_LIMIT="${FILE_SIZE_LIMIT:-5242880}"
export SITE_ADDRESS="${SITE_ADDRESS:-:80}"
export TRUSTED_PROXIES="${TRUSTED_PROXIES:-private_ranges}"
export API_KEY_RATE_LIMIT="${API_KEY_RATE_LIMIT:-60/minute}"
export AUTHENTICATION_RATE_LIMIT="${AUTHENTICATION_RATE_LIMIT:-10/minute}"
export REDIS_SSL_CERT_REQS="${REDIS_SSL_CERT_REQS:-required}"
export CELERY_BROKER_REDIS_DB="${CELERY_BROKER_REDIS_DB:-1}"
export CELERY_VISIBILITY_TIMEOUT="${CELERY_VISIBILITY_TIMEOUT:-3600}"

if [ -n "${CERT_EMAIL:-}" ] && [ -z "${CERT_EMAIL_DIRECTIVE:-}" ]; then
    export CERT_EMAIL_DIRECTIVE="email ${CERT_EMAIL}"
fi

# Ensure log dirs exist even when `/app/logs` is bind-mounted from the host
mkdir -p /app/logs/access /app/logs/error

exec /usr/local/bin/supervisord -c /etc/supervisor/conf.d/supervisor.conf
