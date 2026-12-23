# DFlow — Self-Hosting with Docker Compose

DFlow runs with **8 containers** (5 application services + 3 optional bundled infrastructure services) using **4 prebuilt images** from GitHub Container Registry (`ghcr.io/dinus-open-source-community`).

## Quick Start

Use Bash, curl and Docker with the Compose plugin. Start in a dedicated directory on a host with access to the DFlow images on GHCR.

```sh
mkdir d-flow && cd d-flow
curl -fsSLO https://raw.githubusercontent.com/Dinus-Open-Source-Community/d-flow/preview/scripts/dflow.sh
chmod +x dflow.sh
./dflow.sh
```

1. Press Enter to **Install**. Enter the public URL or accept `http://localhost:8080`.
2. Choose whether you use your own reverse proxy. The default is **yes** for HTTPS and **no** for HTTP. For your own proxy, choose a local upstream port (default `8080`).
3. Confirm the directory and URL. The installer downloads missing Compose files and the environment template, then generates secrets in `.env`. It keeps existing files and never replaces an existing `.env`.
4. Press Enter to **Start**, or choose **n** to configure a reverse proxy, TLS or external services first. Reopen `./dflow.sh` in the same directory to start later.

Start checks the web page and `/api/instances/` through the local HTTP port or the configured TLS URL. Behind a reverse proxy, verify public routing separately. If the image pull fails, check registry access and `DFLOW_VERSION`, then retry **Start** without regenerating secrets.

Run `./dflow.sh install` to skip the menu. Set `DFLOW_NO_ANIMATION=1` for a static banner or `NO_COLOR=1` to disable color. From a source checkout, run `cd deployments/compose && ../../scripts/dflow.sh` to use the bundled manifests.

### Non-interactive setup

With the Compose files and `.env.example` already present, use the existing commands in scripts or CI.

```sh
./dflow.sh init --app-url https://dflow.example.com
./dflow.sh up
```

DFlow listens on `http://localhost:8080` by default (`APP_PORT=8080`), ready to sit behind Nginx, Traefik, Caddy, Cloudflare Tunnel, Coolify, or Dokploy.

---

## HTTPS / Reverse Proxy Modes

### Behind your own reverse proxy

Choose **yes** in the installer or initialize a new deployment non-interactively.

```sh
./dflow.sh init --app-url https://dflow.example.com --reverse-proxy --port 8080
./dflow.sh up
```

For an existing deployment, edit `.env` and run `./dflow.sh up` to apply changes. Disable the built-in TLS override by removing `COMPOSE_FILE` and `TLS_DOMAIN` if previously configured.

```env
APP_URL=https://dflow.example.com
APP_PORT=127.0.0.1:8080
NUM_PROXIES=2
```

Configure your reverse proxy to terminate HTTPS and forward all paths to `http://127.0.0.1:8080`. Preserve the public Host, forward the original scheme and client IP, and support WebSocket upgrades for `/live/`. Set the proxy upload limit to at least `FILE_SIZE_LIMIT`. The installer leaves ports 80 and 443 to your proxy.

- **On the Docker host**, use the loopback upstream above.
- **In another container**, join the proxy to the DFlow Compose network (normally `d-flow_default`) and use `http://web:80`. Loopback inside the proxy refers to that container.
- **On another machine**, change `APP_PORT` to a private host binding such as `10.0.0.5:8080`, restrict access to your proxy and use that address as the upstream.

`NUM_PROXIES=2` counts one external proxy and the bundled gateway. Adjust it for your actual chain. Verify the public URL and `/api/instances/` through your proxy after startup.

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

### Local Filesystem Storage (No `storage` Container)

For single-VPS deployments that want to skip running the bundled Silo S3 container altogether, use `STORAGE_MODE=local-fs`. Uploads are persisted on a shared Docker volume (`local_uploads` mounted at `/code/uploads` on `api` and `worker`) and served through HMAC-signed expiring URLs (`/api/local-storage/*`).

```sh
./dflow.sh init --app-url https://dflow.example.com --local-fs
./dflow.sh up
```

Or set it manually in `.env` (no `STORAGE_SECRET_KEY` required):

```env
COMPOSE_PROFILES=db,valkey
STORAGE_MODE=local-fs
```

`./dflow.sh backup` and `./dflow.sh restore` automatically include the `local_uploads` volume (`local_uploads.tar.gz`).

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

## Migrating from Plane Community Edition

Moving an existing self-hosted Plane `v1.5.1` instance to DFlow? Follow the step-by-step migration guide in [docs/migrating-from-plane.md](../../docs/migrating-from-plane.md) covering PostgreSQL dump/restore, `SECRET_KEY` preservation, and object storage migration (`local` Silo, `local-fs`, and external S3).
