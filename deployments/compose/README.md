# DFlow — Self-Hosting with Docker Compose

DFlow runs with **8 containers** (5 application services + 3 optional bundled infrastructure services) using **4 prebuilt images** from GitHub Container Registry (`ghcr.io/akmmp241`).

## Quick Start

1. **Prepare a deployment directory:**

   ```sh
   mkdir d-flow && cd d-flow
   curl -fsSLO https://raw.githubusercontent.com/akmmp241/d-flow/preview/deployments/compose/docker-compose.yml
   curl -fsSLO https://raw.githubusercontent.com/akmmp241/d-flow/preview/deployments/compose/compose.tls.yml
   curl -fsSLO https://raw.githubusercontent.com/akmmp241/d-flow/preview/deployments/compose/.env.example
   curl -fsSLO https://raw.githubusercontent.com/akmmp241/d-flow/preview/scripts/dflow.sh
   chmod +x dflow.sh
   ```

2. **Initialize `.env` with generated random secrets:**

   ```sh
   ./dflow.sh init --app-url https://dflow.example.com
   ```

3. **Start DFlow:**

   ```sh
   ./dflow.sh up
   # or directly: docker compose up -d
   ```

DFlow listens on `http://localhost:8080` by default (`APP_PORT=8080`), ready to sit behind Nginx, Traefik, Caddy, Cloudflare Tunnel, Coolify, or Dokploy.

---

## HTTPS / Reverse Proxy Modes

### Behind an Existing Reverse Proxy (Default)

Point your proxy (Nginx, Traefik, Cloudflare Tunnel, etc.) to `http://127.0.0.1:8080` and set:

```env
APP_URL=https://dflow.example.com
NUM_PROXIES=2
```

CORS origins, Secure session/CSRF cookies, and HTTPS presigned storage URLs are derived automatically from `APP_URL`.

### Direct VPS with Built-in Caddy Auto-TLS

If your server has ports `80` and `443` free and no external proxy, enable `compose.tls.yml` in `.env`:

```env
COMPOSE_FILE=docker-compose.yml:compose.tls.yml
APP_URL=https://dflow.example.com
TLS_DOMAIN=dflow.example.com
CERT_EMAIL=admin@example.com
NUM_PROXIES=1
```

Then run `docker compose up -d`.

---

## Using External Infrastructure

Bundled infrastructure is controlled by `COMPOSE_PROFILES=db,valkey,storage` in `.env`. Remove any service you prefer to host externally — **no edits to `docker-compose.yml` are required**.

### External PostgreSQL

```env
COMPOSE_PROFILES=valkey,storage
DATABASE_URL=postgresql://user:password@db.example.com:5432/dflow
```

### External Valkey / Redis

```env
COMPOSE_PROFILES=db,storage
REDIS_URL=rediss://user:password@valkey.example.com:6379/0
```

Celery automatically uses logical DB `1` derived from `REDIS_URL` (isolated from Django cache DB `0`).

### External S3 / Cloudflare R2 / DigitalOcean Spaces

```env
COMPOSE_PROFILES=db,valkey
STORAGE_MODE=s3
AWS_REGION=ap-southeast-1
AWS_ACCESS_KEY_ID=your-access-key
AWS_SECRET_ACCESS_KEY=your-secret-key
AWS_S3_BUCKET_NAME=dflow-uploads
AWS_S3_ENDPOINT_URL=https://s3.ap-southeast-1.amazonaws.com
```

---

## Day-2 Operations (`dflow.sh`)

```sh
./dflow.sh status                  # Check running services
./dflow.sh logs api                # Tail logs for a service (or all)
./dflow.sh upgrade                 # Pull latest images and recreate containers
./dflow.sh backup                  # Dump PostgreSQL + archive uploads volume into ./backups/<timestamp>
./dflow.sh restore ./backups/<ts>  # Restore PostgreSQL + uploads volume from backup
```

Configure SMTP email and OAuth providers from the instance admin console at `/god-mode` after first boot.
