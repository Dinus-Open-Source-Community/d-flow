# DFlow All-In-One (AIO) Container

The DFlow AIO image bundles all application processes into a single container for platforms that prefer one app container backed by managed PostgreSQL, Valkey/Redis, and S3-compatible storage (such as AWS S3, Cloudflare R2, or DigitalOcean Spaces).

Included processes (managed by `supervisord`):

- **Caddy Gateway** (`:80` / `:443`): serves `web` (`/`) and `admin` (`/god-mode`), proxies `/api`, `/auth`, `/spaces`, `/live`
- **Django API** (`127.0.0.1:3004`): runs database migrations automatically on startup
- **Celery Worker + Beat**: single process (`celery -A plane worker -B`)
- **Space SSR** (`127.0.0.1:3002`)
- **Live Server** (`127.0.0.1:3005`)

## Quick Start

```sh
docker run --name d-flow-aio -d \
  -p 8080:80 \
  -e APP_URL=https://dflow.example.com \
  -e DATABASE_URL=postgresql://user:pass@db-host:5432/dflow \
  -e REDIS_URL=redis://valkey-host:6379/0 \
  -e SECRET_KEY="$(openssl rand -hex 32)" \
  -e LIVE_SERVER_SECRET_KEY="$(openssl rand -hex 32)" \
  -e AWS_REGION=ap-southeast-1 \
  -e AWS_ACCESS_KEY_ID=your-access-key \
  -e AWS_SECRET_ACCESS_KEY=your-secret-key \
  -e AWS_S3_BUCKET_NAME=dflow-uploads \
  -e AWS_S3_ENDPOINT_URL=https://s3.ap-southeast-1.amazonaws.com \
  ghcr.io/dinus-open-source-community/d-flow-aio:latest
```

All environment variables passed via `-e` take effect directly — CORS origins, Secure cookies, and Celery broker DB `1` are derived automatically from `APP_URL` and `REDIS_URL`.

### Using Local Filesystem Storage (No S3 Required)

Pass `-e STORAGE_MODE=local-fs` and mount a persistent volume at `/app/uploads` to store uploads directly on disk without configuring any `AWS_*` credentials:

```sh
docker run --name d-flow-aio -d \
  -p 8080:80 \
  -v dflow_uploads:/app/uploads \
  -e APP_URL=https://dflow.example.com \
  -e DATABASE_URL=postgresql://user:pass@db-host:5432/dflow \
  -e REDIS_URL=redis://valkey-host:6379/0 \
  -e SECRET_KEY="$(openssl rand -hex 32)" \
  -e LIVE_SERVER_SECRET_KEY="$(openssl rand -hex 32)" \
  -e STORAGE_MODE=local-fs \
  ghcr.io/dinus-open-source-community/d-flow-aio:latest
```

## Optional Environment Variables

| Variable           | Default          | Description                                                                                    |
| ------------------ | ---------------- | ---------------------------------------------------------------------------------------------- |
| `SITE_ADDRESS`     | `:80`            | Set to your domain (e.g. `dflow.example.com`) and map `-p 80:80 -p 443:443` for Caddy Auto-TLS |
| `CERT_EMAIL`       | _(empty)_        | ACME account email for Caddy Auto-TLS                                                          |
| `GUNICORN_WORKERS` | `2`              | Gunicorn worker processes                                                                      |
| `FILE_SIZE_LIMIT`  | `5242880`        | Max upload size in bytes (5 MB)                                                                |
| `TRUSTED_PROXIES`  | `private_ranges` | Space-separated proxy CIDRs                                                                    |
| `NUM_PROXIES`      | _(unset)_        | Number of proxy hops in front of DFlow for client IP rate limiting                             |

## Building Locally

From the repository root (after building or pulling the 4 component images):

```sh
docker build -f deployments/aio/Dockerfile \
  --build-arg DFLOW_VERSION=latest \
  -t ghcr.io/dinus-open-source-community/d-flow-aio:latest .
```
