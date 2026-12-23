# DFlow — Environment Variables & Deployment Simplification Design

This document captures the target architecture for simplifying DFlow's environment variable contract and deployment topology, aligned with [FORK.md](../FORK.md): _simplicity-first_ for small-to-medium organizations and communities (<50 members), minimal infrastructure dependencies, strong security defaults, and minimal upstream core edits.

## Summary of Changes

| Dimension               | Previous State                                                                  | Target State                                                                                                                                    |
| ----------------------- | ------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| Production `.env`       | ~55 variables across inconsistent templates                                     | **5 required variables** (`APP_URL`, `SECRET_KEY`, `LIVE_SERVER_SECRET_KEY`, `POSTGRES_PASSWORD`, `STORAGE_SECRET_KEY`) + clean optional blocks |
| Local dev `.env`        | 6 separate `.env` files synced via `sed` in `setup.sh`                          | **1 root `.env`** (near zero-config defaults in dev)                                                                                            |
| Compose containers      | 12 containers (3 Caddy instances, 4 API containers)                             | **8 containers** (5 always-on app services + 3 bundled infra services via `COMPOSE_PROFILES`)                                                   |
| Docker images in CI     | 6 images (3 separate `xcaddy` Go builds)                                        | **4 images** (`web`, `space`, `live`, `api`) + optional `aio`, with **1 `xcaddy` build**                                                        |
| Default port & TLS      | Ports `80`/`443` with Swarm `mode: host`                                        | Single HTTP port (`APP_PORT=8080`) for external proxies + optional `compose.tls.yml` for Caddy Auto-TLS (`80`/`443`)                            |
| Project & volume naming | `plane-app`, `plane` DB/user                                                    | `d-flow` project name; `dflow` Postgres user/database                                                                                           |
| Deployment paths        | 5 overlapping paths (root compose, 743-line CLI bash, 640-line Swarm, AIO, K8s) | **Docker Compose** (primary, bundled/external infra via `COMPOSE_PROFILES`) + **AIO** (optional) + concise `scripts/dflow.sh` helper            |

---

## 1. Environment Variable Contract

### 1.1 Production `.env`

All production deployments (Compose and AIO) share one consistent contract:

```env
# --- 1. Required ---
COMPOSE_PROJECT_NAME=d-flow             # Docker Compose project name
APP_URL=http://localhost:8080           # Public base URL, e.g. https://dflow.example.com
SECRET_KEY=                             # Unique random secret (`openssl rand -hex 32`)
LIVE_SERVER_SECRET_KEY=                 # Unique random secret (`openssl rand -hex 32`)
POSTGRES_PASSWORD=                      # Required when using bundled `db`
STORAGE_SECRET_KEY=                     # Required when using bundled `storage`

# --- 2. Bundled Infrastructure Profiles ---
# Remove any service you host externally (e.g., COMPOSE_PROFILES=valkey,storage)
COMPOSE_PROFILES=db,valkey,storage

# --- 3. Port & Optional Caddy Auto-TLS ---
APP_PORT=8080                           # Local HTTP port behind Nginx/Traefik/Cloudflare/Coolify
# For direct VPS Auto-TLS without an external proxy:
# COMPOSE_FILE=docker-compose.yml:compose.tls.yml
# TLS_DOMAIN=dflow.example.com
# CERT_EMAIL=admin@example.com

# --- 4. External Infrastructure (optional) ---
# DATABASE_URL=postgresql://user:pass@host:5432/dflow
# REDIS_URL=redis://host:6379/0
# STORAGE_MODE=s3                       # Default: local (bundled Silo). Use `s3` for AWS S3 / R2 / DO Spaces
# AWS_REGION=ap-southeast-1
# AWS_ACCESS_KEY_ID=
# AWS_SECRET_ACCESS_KEY=
# AWS_S3_BUCKET_NAME=uploads
# AWS_S3_ENDPOINT_URL=https://s3.ap-southeast-1.amazonaws.com
```

### 1.2 Automatic Derivation to Internal Variables (Upstream-Friendly)

Internal Django and Node variable names remain supported so upstream merges stay low-friction:

| User Variable                         | Internal Variable(s)                                                               | Derivation                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| ------------------------------------- | ---------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `APP_URL`                             | `WEB_URL`                                                                          | Mapped in Compose (`WEB_URL: ${APP_URL}`) and supported as fallback (`os.environ.get("WEB_URL") or os.environ.get("APP_URL")`) in `apps/api/plane/settings/common.py`.                                                                                                                                                                                                                                                                                                                                                                                                                          |
| `APP_URL`                             | `CORS_ALLOWED_ORIGINS`                                                             | Auto-derived from `WEB_URL` when unset (`_cors_settings` in `common.py`).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| `APP_URL`                             | `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`                                      | Auto-enabled when `WEB_URL` starts with `https://` (`_cookies_secure` in `common.py`).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| `APP_URL`                             | `MINIO_ENDPOINT_SSL`                                                               | Auto-inferred as `https` when `MINIO_ENDPOINT_SSL` is unset and `WEB_URL`/`APP_URL` starts with `https://` (or `request.is_secure()`) in `apps/api/plane/settings/storage.py`.                                                                                                                                                                                                                                                                                                                                                                                                                  |
| `POSTGRES_PASSWORD` / `DATABASE_URL`  | `DATABASE_URL`                                                                     | Defaults to `postgresql://${POSTGRES_USER:-dflow}:${POSTGRES_PASSWORD}@db:5432/${POSTGRES_DB:-dflow}`; overridden automatically when `DATABASE_URL` is provided.                                                                                                                                                                                                                                                                                                                                                                                                                                |
| `REDIS_URL`                           | `REDIS_URL`, `CELERY_BROKER_URL`                                                   | Defaults to `redis://valkey:6379/0`; Celery broker automatically derives DB `1` in `common.py`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| `STORAGE_MODE` / `STORAGE_SECRET_KEY` | `USE_MINIO`, `USE_LOCAL_FS_STORAGE`, `LOCAL_STORAGE_ROOT`, `AWS_*`, `MINIO_ROOT_*` | `STORAGE_MODE=local` (default) → `USE_MINIO=1`, `AWS_S3_ENDPOINT_URL=http://storage:9000`, `AWS_ACCESS_KEY_ID=${STORAGE_ACCESS_KEY:-dflow}`, `AWS_SECRET_ACCESS_KEY=${STORAGE_SECRET_KEY}`. `STORAGE_MODE=local-fs` → `USE_LOCAL_FS_STORAGE=True`, `USE_MINIO=0`, stores objects directly under `LOCAL_STORAGE_ROOT` (`/code/uploads`, shared volume between `api` and `worker`) with HMAC-signed upload/download endpoints (`/api/local-storage/*`) so `storage` can be omitted from `COMPOSE_PROFILES`. `STORAGE_MODE=s3` → `USE_MINIO=0`. Explicit `USE_MINIO` still overrides `local`/`s3`. |
| `AWS_S3_BUCKET_NAME`                  | Caddy upload route                                                                 | Caddy uses `{$AWS_S3_BUCKET_NAME:uploads}` directly; duplicate `BUCKET_NAME` is removed.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |

### 1.3 Single `.env` for Local Development and Tests

- **Frontend (`apps/web`, `apps/admin`, `apps/space`):** `vite.config.ts` loads the repository root `.env` (with optional app-local `.env` override) and injects localhost defaults during `vite serve` only (`command === "serve"`). Production builds keep relative URLs (`""`).
- **Live (`apps/live`):** `apps/live/src/env.ts` loads the root `.env` (with optional local `.env` override) and applies safe dev defaults when `NODE_ENV !== "production"`. `apps/live/package.json` drops the strict `--env-file=.env` flag so missing local `.env` files never crash startup.
- **Local backend (`docker-compose-local.yml`):** Reads only the root `.env` (`required: false`) with development defaults.
- **Backend tests (`docker-compose-test.yml`):** Uses `required: false` with self-contained defaults so the test stack runs out of the box without running `./setup.sh` first.

---

## 2. Deployment Architecture

### 2.1 Consolidated Topology (8 Containers, 4 Images)

```mermaid
flowchart LR
    Client["Browser / External Proxy\n(Nginx · Traefik · Cloudflare · Coolify)"]

    subgraph App["Application Services (always active — 5 containers, 4 images)"]
        Web["web (Caddy Gateway)\n:8080 (or :80/:443 TLS)\nStatic SPA: / & /god-mode"]
        API["api (Django ASGI)\n:8000 · Auto-migrate on boot"]
        Worker["worker (Celery + Beat -B)\nBackground tasks & scheduler"]
        Space["space (React Router SSR)\n:3000 (/spaces/*)"]
        Live["live (Node Collab)\n:3000 (/live/*)"]
    end

    subgraph Infra["Bundled Infra (COMPOSE_PROFILES=db,valkey,storage — 3 containers)"]
        DB[("db\nPostgreSQL 15")]
        Valkey[("valkey\nValkey 7.2\nDB 0: Cache · DB 1: Celery")]
        Storage[("storage\nSilo S3 :9000")]
    end

    Client --> Web
    Web -- "/api/*, /auth/*, /static/*" --> API
    Web -- "/spaces/*" --> Space
    Web -- "/live/*" --> Live
    Web -- "/uploads/* (local mode)" --> Storage
    API --> DB
    API --> Valkey
    API --> Storage
    Worker --> DB
    Worker --> Valkey
    Worker --> Storage
    Live --> API
    Live --> Valkey
    Space --> API
```

### 2.2 Service Consolidation Details

1. **Merged `d-flow-web` gateway (`deployments/docker/Dockerfile.web` + `deployments/docker/Caddyfile`):**
   - Consolidates `proxy`, `web`, and `admin` into a single Caddy container serving `/` (web SPA) and `/god-mode/*` (admin SPA) directly, while reverse-proxying `/api/*`, `/auth/*`, `/static/*`, `/spaces/*`, `/live/*`, and `/{$AWS_S3_BUCKET_NAME:uploads}/*`.
   - Cuts CI `xcaddy` Go builds from 3 to 1 and shares `pnpm` dependency installation across `web` and `admin`.
2. **In-boot migration on `api` (`RUN_MIGRATIONS=1`):**
   - `apps/api/bin/docker-entrypoint-api.sh` runs `python manage.py migrate --noinput` when `RUN_MIGRATIONS=1`, removing the separate `migrator` container for single-replica deployments while keeping `RUN_MIGRATIONS=0` available for multi-replica setups.
3. **Embedded Beat on `worker` (`CELERY_EMBED_BEAT=1`):**
   - `apps/api/bin/docker-entrypoint-worker.sh` runs `celery -A plane worker -B -l info` when `CELERY_EMBED_BEAT=1`, removing the separate `beat-worker` container. Uses `django_celery_beat`'s `DatabaseScheduler` (no local schedule file required).
4. **Always-on `space` and `live`:**
   - Both `space` and `live` remain enabled by default in Compose so public pages and collaborative editing work out of the box.
5. **Single-port default + optional TLS (`compose.tls.yml`):**
   - Default `deployments/compose/docker-compose.yml` exposes only `${APP_PORT:-8080}:80` with `SITE_ADDRESS=:80`.
   - Direct VPS TLS uses `deployments/compose/compose.tls.yml` (`80:80`, `443:443`, `SITE_ADDRESS=${TLS_DOMAIN}`, `CERT_EMAIL`, persistent Caddy volumes).
6. **Optional AIO (`deployments/aio/`):**
   - Consumes the 4 consolidated images (`d-flow-web`, `d-flow-api`, `d-flow-space`, `d-flow-live`), uses the exact same `APP_URL` / `SECRET_KEY` / `LIVE_SERVER_SECRET_KEY` / `DATABASE_URL` / `REDIS_URL` / `AWS_*` env contract, and removes the `plane.env` mutation mechanism so runtime `-e` flags always take effect.
7. **CLI Helper (`scripts/dflow.sh`):**
   - Replaces the legacy 743-line interactive Plane installer and 640-line Swarm script with a concise, non-interactive-friendly script supporting `init` (generates `.env` with `COMPOSE_PROJECT_NAME=d-flow` and strong random secrets), `up`, `down`, `restart`, `logs`, `upgrade`, `backup`, and `restore`.
