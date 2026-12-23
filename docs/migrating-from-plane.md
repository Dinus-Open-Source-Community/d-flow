# Migrating from Plane Community Edition to DFlow

This guide walks through migrating an existing self-hosted **Plane Community Edition** deployment to **DFlow** without data loss.

## Supported Baseline & Compatibility

DFlow is an independent fork of Plane Community Edition. The exact upstream baseline currently incorporated into DFlow is recorded in [`UPSTREAM_BASE.json`](../UPSTREAM_BASE.json):

- **Baseline version:** Plane Community Edition `v1.5.1`
- **Upstream revision:** `723bb178f97b87e80a23df9eed134eb1388d7465`

> [!IMPORTANT]
> Check your Plane version before migrating.
>
> - **Running Plane `v1.5.1`:** Database schema and migrations are 100% compatible with DFlow. Proceed directly with this guide.
> - **Running an older Plane version (`< v1.5.1`):** Upgrade your Plane instance to `v1.5.1` first and confirm all Plane migrations succeed before migrating to DFlow.
> - **Running a newer Plane version (`> v1.5.1`):** Wait until DFlow syncs with that upstream version, as newer Plane releases may introduce database migrations that DFlow does not yet include.

### What Changes During Migration

| Component                          | Plane CE (`v1.5.1`)                                                        | DFlow                                                                                                                             | Migration Action                                                                                 |
| ---------------------------------- | -------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| **PostgreSQL**                     | `postgres:15.7-alpine` (`plane` user/DB, volume `plane-app_pgdata`)        | `postgres:15.7-alpine` (`dflow` user/DB, volume `d-flow_pgdata`)                                                                  | Logical `pg_dump` (`--no-owner --no-acl`) and restore, or reuse existing external PostgreSQL     |
| **Object Storage**                 | Bundled Silo S3 (`plane-minio`, volume `plane-app_uploads`) or external S3 | Bundled Silo S3 (`storage`, `STORAGE_MODE=local`), local filesystem (`STORAGE_MODE=local-fs`), or external S3 (`STORAGE_MODE=s3`) | Copy volume, mirror via S3 (`local-fs`), or point to the same external S3 bucket                 |
| **Encrypted Admin Settings**       | `InstanceConfiguration` encrypted with `SECRET_KEY` (Fernet)               | Same encryption format                                                                                                            | **Keep the same `SECRET_KEY`** from `plane.env` (or re-encrypt when rotating)                    |
| **Redis / Valkey**                 | `plane-redis` (Valkey 7.2, cache/sessions/live)                            | `valkey` (Valkey 7.2: DB `0` cache, DB `1` Celery broker)                                                                         | **No migration needed** — ephemeral data; users simply sign in again                             |
| **RabbitMQ**                       | `plane-mq` (Celery broker)                                                 | **Removed** (Celery uses Valkey DB `1`)                                                                                           | **No migration needed** — stop Plane cleanly so queued jobs drain first                          |
| **App Containers & Ports**         | 12 containers; `proxy` binds `:80` / `:443`                                | 8 containers (5 app + 3 optional infra); `web` binds `APP_PORT=8080` by default (or `:80`/`:443` via `compose.tls.yml`)           | Update reverse proxy upstream or enable `compose.tls.yml`                                        |
| **Removed / Changed Integrations** | Unsplash cover search, Billing & Plans UI, telemetry on by default         | Unsplash and Billing removed; telemetry off by default for new installs                                                           | Existing Unsplash cover URLs still render; disable telemetry and rename instance in `/god-mode/` |

---

## Prerequisites & Safety Rules

Before starting:

1. **Schedule a short maintenance window.** Stop user writes on Plane before taking the final database dump so no work items or uploads are missed.
2. **Ensure sufficient free disk space** for a full PostgreSQL dump and a copy of your uploads storage.
3. **Locate your Plane installation directory** (commonly `plane-app/` containing `docker-compose.yaml` and `plane.env`).
4. **Never mutate or delete your Plane volumes** until DFlow has been verified in production. This guarantees a clean, instant rollback.

> [!CAUTION]
> **Preserve `SECRET_KEY` from Plane.**
> DFlow and Plane derive a Fernet encryption key from `SECRET_KEY` to encrypt sensitive rows in `InstanceConfiguration` (such as SMTP password and Google/GitHub/GitLab/Gitea OAuth client secrets). If you generate a brand-new `SECRET_KEY` without re-encrypting those rows, all encrypted `/god-mode/` settings will fail to decrypt.
>
> If your Plane instance still uses a known insecure placeholder key (such as `change-this-key-on-deployment`), see [Rotating an Insecure `SECRET_KEY`](#rotating-an-insecure-secret_key) after restoring your database.

---

## Step 1: Collect Configuration & Back Up Plane

### 1.1 Record Key Values from `plane.env`

Open your existing Plane environment file (typically `plane-app/plane.env`) and note the following values:

```sh
cd /path/to/plane-app

grep -E '^(WEB_URL|APP_DOMAIN|SECRET_KEY|LIVE_SERVER_SECRET_KEY|POSTGRES_USER|POSTGRES_DB|DATABASE_URL|USE_MINIO|AWS_|FILE_SIZE_LIMIT|NUM_PROXIES|TRUSTED_PROXIES|WEBHOOK_ALLOWED_)' plane.env
```

Keep these values handy for [Step 2](#step-2-initialize-dflow-and-map-environment-variables).

### 1.2 Create a Migration Backup Directory

```sh
export MIGRATION_DIR="$HOME/plane-to-dflow-backup-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$MIGRATION_DIR"
chmod 700 "$MIGRATION_DIR"
```

### 1.3 Stop Plane Application Services (Keep DB & Storage Running)

Stopping the app and worker containers first prevents new writes and lets in-flight jobs finish while keeping `plane-db` and `plane-minio` online for a clean export:

```sh
cd /path/to/plane-app
docker compose --env-file plane.env stop proxy web space admin live api worker beat-worker migrator plane-mq plane-redis
```

_(If your Compose file uses different service names, adjust the list so only the database and object storage containers remain running.)_

### 1.4 Dump the PostgreSQL Database

Use `pg_dump` with **`--no-owner --no-acl`** so the dump restores cleanly into DFlow's default `dflow` role and database without role-mismatch errors.

**If using Plane's bundled `plane-db` container:**

```sh
# Load POSTGRES_USER and POSTGRES_DB from plane.env (defaults: plane / plane)
PG_USER=$(grep -m1 '^POSTGRES_USER=' plane.env | cut -d'=' -f2-)
PG_DB=$(grep -m1 '^POSTGRES_DB=' plane.env | cut -d'=' -f2-)
PG_USER=${PG_USER:-plane}
PG_DB=${PG_DB:-plane}

docker compose --env-file plane.env exec -T plane-db \
  pg_dump -U "$PG_USER" -d "$PG_DB" --no-owner --no-acl --clean --if-exists \
  | gzip > "$MIGRATION_DIR/database.sql.gz"
```

**If using an external PostgreSQL server** (runs `pg_dump` inside a one-shot container — no local `postgresql-client` required; add `--network host` if PostgreSQL listens on the VM's `localhost`):

```sh
docker run --rm -e PLANE_DATABASE_URL="$PLANE_DATABASE_URL" postgres:15.7-alpine \
  sh -c 'pg_dump "$PLANE_DATABASE_URL" --no-owner --no-acl --clean --if-exists' \
  | gzip > "$MIGRATION_DIR/database.sql.gz"
```

Verify the dump is non-empty and valid gzip:

```sh
gzip -t "$MIGRATION_DIR/database.sql.gz" && ls -lh "$MIGRATION_DIR/database.sql.gz"
```

### 1.5 Back Up Object Storage

Choose the step that matches how Plane currently stores uploads:

- **Bundled Plane Silo/MinIO (`USE_MINIO=1`, default):**
  Find the exact uploads volume name (typically `plane-app_uploads`):

  ```sh
  docker volume ls --format '{{.Name}}' | grep uploads
  ```

  Stop `plane-minio` first so the volume snapshot is completely consistent, then archive it:

  ```sh
  docker compose --env-file plane.env stop plane-minio

  docker run --rm \
    -v plane-app_uploads:/data:ro \
    -v "$MIGRATION_DIR":/backup \
    alpine tar -czf /backup/plane-uploads.tar.gz -C /data .
  ```

  > [!NOTE]
  > If you plan to migrate from Plane's bundled MinIO/Silo into DFlow's **`STORAGE_MODE=local-fs`** (filesystem storage without a Silo container), you will also need `plane-minio` temporarily running during [Step 4 (Option B)](#option-b-local-filesystem-storage-storage_modelocal-fs) so an S3 client (`mc`) can export raw objects out of Silo's internal `xl.meta` format. Still keep `plane-uploads.tar.gz` as your backup.

- **External S3 / Cloudflare R2 / DigitalOcean Spaces (`USE_MINIO=0`):**
  No volume copy is required. Ensure bucket versioning or a backup snapshot is enabled with your S3 provider before continuing.

### 1.6 Stop Remaining Plane Containers

Stop `plane-db` (and `plane-minio`, unless you are about to run Option B in Step 4 right away) so Plane releases ports and resources:

```sh
cd /path/to/plane-app
docker compose --env-file plane.env stop
```

Do **not** run `docker compose down -v` — keep Plane's volumes intact until migration is verified.

---

## Step 2: Initialize DFlow and Map Environment Variables

### 2.1 Create the DFlow Deployment Directory

Create a separate directory for DFlow (do not overwrite your `plane-app/` directory):

```sh
mkdir -p "$HOME/d-flow" && cd "$HOME/d-flow"
curl -fsSLO https://raw.githubusercontent.com/Dinus-Open-Source-Community/d-flow/preview/scripts/dflow.sh
chmod +x dflow.sh
curl -fsSLO https://raw.githubusercontent.com/Dinus-Open-Source-Community/d-flow/preview/deployments/compose/docker-compose.yml
curl -fsSLO https://raw.githubusercontent.com/Dinus-Open-Source-Community/d-flow/preview/deployments/compose/compose.tls.yml
curl -fsSLO https://raw.githubusercontent.com/Dinus-Open-Source-Community/d-flow/preview/deployments/compose/.env.example
```

_(If deploying from a local clone of this repository, copy the files from `deployments/compose/` and `scripts/dflow.sh` instead.)_

Initialize `.env` with generated defaults (pass `--reverse-proxy` if DFlow will sit behind Nginx/Caddy/Traefik, and/or `--local-fs` if you want filesystem uploads without Silo):

```sh
./dflow.sh init --app-url https://dflow.example.com
```

### 2.2 Map `plane.env` Values into DFlow's `.env`

Edit `.env` in your DFlow directory and transfer the required values from `plane.env`:

| Plane (`plane.env`)                                                                                                                                         | DFlow (`.env`)                                                                | Notes                                                                                                                                                                                      |
| ----------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `WEB_URL` (or `http(s)://${APP_DOMAIN}`)                                                                                                                    | `APP_URL`                                                                     | Public origin without trailing slash (e.g. `https://dflow.example.com`). Automatically derives `WEB_URL`, `CORS_ALLOWED_ORIGINS`, Secure cookies, and HTTPS presigned URLs.                |
| `SECRET_KEY`                                                                                                                                                | `SECRET_KEY`                                                                  | **Copy verbatim from `plane.env`** so encrypted `InstanceConfiguration` values continue to decrypt.                                                                                        |
| `LIVE_SERVER_SECRET_KEY`                                                                                                                                    | `LIVE_SERVER_SECRET_KEY`                                                      | Keep generated value or copy from `plane.env`.                                                                                                                                             |
| `POSTGRES_USER` / `POSTGRES_DB` / `POSTGRES_PASSWORD`                                                                                                       | `POSTGRES_PASSWORD`                                                           | For bundled `db`, keep DFlow's generated `POSTGRES_PASSWORD` (default user/DB `dflow`) — our `--no-owner --no-acl` dump restores cleanly into it.                                          |
| `DATABASE_URL` (external PostgreSQL)                                                                                                                        | `DATABASE_URL`                                                                | Set `DATABASE_URL` and remove `db` from `COMPOSE_PROFILES` (e.g. `COMPOSE_PROFILES=valkey,storage`).                                                                                       |
| `REDIS_URL` (external Valkey/Redis)                                                                                                                         | `REDIS_URL`                                                                   | Optional. If using external Valkey/Redis, remove `valkey` from `COMPOSE_PROFILES`. Celery automatically uses DB `1`.                                                                       |
| `RABBITMQ_*` / `AMQP_URL`                                                                                                                                   | _(not used)_                                                                  | **Omit.** DFlow uses Valkey DB `1` as the Celery broker.                                                                                                                                   |
| `USE_MINIO=1`                                                                                                                                               | `STORAGE_MODE=local`                                                          | Default. Keep `storage` in `COMPOSE_PROFILES`. Set `AWS_S3_BUCKET_NAME` to match Plane's bucket (default `uploads`).                                                                       |
| `USE_MINIO=1` → migrating to filesystem                                                                                                                     | `STORAGE_MODE=local-fs`                                                       | Remove `storage` from `COMPOSE_PROFILES` (`COMPOSE_PROFILES=db,valkey`). Clear `STORAGE_SECRET_KEY`. Follow [Option B](#option-b-local-filesystem-storage-storage_modelocal-fs) in Step 4. |
| `USE_MINIO=0` (external S3/R2/Spaces)                                                                                                                       | `STORAGE_MODE=s3`                                                             | Remove `storage` from `COMPOSE_PROFILES` and copy `AWS_REGION`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_S3_BUCKET_NAME`, `AWS_S3_ENDPOINT_URL`.                                 |
| `SITE_ADDRESS` / `CERT_EMAIL` (direct VPS TLS)                                                                                                              | `COMPOSE_FILE=docker-compose.yml:compose.tls.yml`, `TLS_DOMAIN`, `CERT_EMAIL` | For direct ports `80`/`443` Auto-TLS without an external reverse proxy. Set `NUM_PROXIES=1`.                                                                                               |
| `LISTEN_HTTP_PORT` (behind external proxy)                                                                                                                  | `APP_PORT=127.0.0.1:8080`, `NUM_PROXIES=2`                                    | Configure your external proxy to forward all paths (with WebSocket upgrade for `/live/`) to `127.0.0.1:8080`.                                                                              |
| `FILE_SIZE_LIMIT`, `GUNICORN_WORKERS`, `TRUSTED_PROXIES`, `API_KEY_RATE_LIMIT`, `AUTHENTICATION_RATE_LIMIT`, `WEBHOOK_ALLOWED_IPS`, `WEBHOOK_ALLOWED_HOSTS` | Same variable names                                                           | Copy any custom values you tuned in Plane.                                                                                                                                                 |

> [!TIP]
> **If `AWS_S3_BUCKET_NAME` in Plane was customized** (anything other than `uploads`), make sure to set the exact same `AWS_S3_BUCKET_NAME` in DFlow's `.env`. Both Django and DFlow's Caddy gateway read `AWS_S3_BUCKET_NAME` directly.

---

## Step 3: Restore the PostgreSQL Database

### Option A: Bundled DFlow PostgreSQL (`db` in `COMPOSE_PROFILES`)

Start only the `db` container and wait for it to accept connections:

```sh
cd "$HOME/d-flow"
docker compose up -d db

PG_USER=$(grep -m1 '^POSTGRES_USER=' .env | cut -d'=' -f2-)
PG_DB=$(grep -m1 '^POSTGRES_DB=' .env | cut -d'=' -f2-)
PG_USER=${PG_USER:-dflow}
PG_DB=${PG_DB:-dflow}

until docker compose exec -T db pg_isready -U "$PG_USER" -d "$PG_DB" >/dev/null 2>&1; do
  sleep 1
done
```

Restore the Plane SQL dump into DFlow's database:

```sh
gunzip -c "$MIGRATION_DIR/database.sql.gz" \
  | docker compose exec -T db psql -U "$PG_USER" -d "$PG_DB" -v ON_ERROR_STOP=1 >/dev/null
```

Verify core tables were populated:

```sh
docker compose exec -T db psql -U "$PG_USER" -d "$PG_DB" \
  -c "SELECT (SELECT count(*) FROM users) AS users, (SELECT count(*) FROM workspaces) AS workspaces, (SELECT count(*) FROM projects) AS projects, (SELECT count(*) FROM issues) AS issues, (SELECT count(*) FROM file_assets) AS assets;"
```

### Option B: External PostgreSQL

You have two choices:

1. **Safer (clone into a new database):** Create a new database (for example `dflow`) on your PostgreSQL server, restore `$MIGRATION_DIR/database.sql.gz` into it (using a one-shot container if `psql` is not installed on the host; add `--network host` for `localhost`), and point `DATABASE_URL` in DFlow's `.env` to the new database. Plane's original database stays untouched for instant rollback:

   ```sh
   gunzip -c "$MIGRATION_DIR/database.sql.gz" \
     | docker run --rm -i -e DFLOW_DATABASE_URL="$DFLOW_DATABASE_URL" postgres:15.7-alpine \
       sh -c 'psql "$DFLOW_DATABASE_URL" -v ON_ERROR_STOP=1 >/dev/null'
   ```

2. **In-place reuse:** Point `DATABASE_URL` in DFlow's `.env` directly to the existing Plane database (ensure Plane containers remain stopped and you still have a verified `$MIGRATION_DIR/database.sql.gz` backup).

---

## Step 4: Migrate Object Storage / File Uploads

Follow **one** of the three options below matching your `STORAGE_MODE` in DFlow's `.env`.

### Option A: Bundled Silo S3 (`STORAGE_MODE=local`, default)

Both Plane `v1.5.1` and DFlow run the same Silo S3 release (`docker.io/pgsty/silo:RELEASE.2026-09-16T00-00-00Z`) and mount the uploads volume at `/export`.

1. Ensure the `storage` container is stopped and create the DFlow uploads volume (`d-flow_uploads` by default, using your `COMPOSE_PROJECT_NAME`):

   ```sh
   cd "$HOME/d-flow"
   PROJECT_NAME=$(grep -m1 '^COMPOSE_PROJECT_NAME=' .env | cut -d'=' -f2-)
   PROJECT_NAME=${PROJECT_NAME:-d-flow}

   docker volume create "${PROJECT_NAME}_uploads"
   ```

2. Extract the Plane uploads archive into DFlow's uploads volume:

   ```sh
   docker run --rm \
     -v "${PROJECT_NAME}_uploads":/data \
     -v "$MIGRATION_DIR":/backup:ro \
     alpine sh -c 'rm -rf /data/* /data/.[!.]* /data/..?* 2>/dev/null || true; tar -xzf /backup/plane-uploads.tar.gz -C /data'
   ```

3. Verify your bucket exists after `storage` starts (Step 5 runs `python manage.py create_bucket` automatically, which checks the existing bucket without overwriting objects).

> [!NOTE]
> If Silo reports a root-credential mismatch on an existing `/export` directory, set `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` in DFlow's `.env` to the same values that Plane's `plane-minio` used in `plane.env`.

### Option B: Local Filesystem Storage (`STORAGE_MODE=local-fs`)

> [!WARNING]
> **Do not** copy or extract `plane-uploads.tar.gz` directly into `d-flow_local_uploads`.
> Silo/MinIO stores objects inside `/export` using its internal `xl.meta` erasure/metadata layout, whereas DFlow's `local-fs` backend expects plain files at `/code/uploads/<workspace_id>/<uuid>-<filename>` (no bucket prefix and no `xl.meta` wrappers). Always export objects through the S3 API.

1. Temporarily start Plane's `plane-minio` container so its S3 API is reachable:

   ```sh
   cd /path/to/plane-app
   docker compose --env-file plane.env start plane-minio
   ```

2. Identify Plane's Docker network and MinIO credentials from `plane.env`:

   ```sh
   PLANE_MINIO_CONTAINER=$(docker compose --env-file plane.env ps -q plane-minio)
   PLANE_NET=$(docker inspect -f '{{range $k, $v := .NetworkSettings.Networks}}{{$k}} {{end}}' "$PLANE_MINIO_CONTAINER" | awk '{print $1}')
   PLANE_S3_KEY=$(grep -m1 '^AWS_ACCESS_KEY_ID=' plane.env | cut -d'=' -f2-)
   PLANE_S3_SECRET=$(grep -m1 '^AWS_SECRET_ACCESS_KEY=' plane.env | cut -d'=' -f2-)
   PLANE_BUCKET=$(grep -m1 '^AWS_S3_BUCKET_NAME=' plane.env | cut -d'=' -f2-)
   PLANE_S3_KEY=${PLANE_S3_KEY:-access-key}
   PLANE_S3_SECRET=${PLANE_S3_SECRET:-secret-key}
   PLANE_BUCKET=${PLANE_BUCKET:-uploads}
   ```

3. Create DFlow's `local_uploads` volume and mirror all objects from Plane's bucket directly into it using the official MinIO Client (`minio/mc`):

   ```sh
   cd "$HOME/d-flow"
   PROJECT_NAME=$(grep -m1 '^COMPOSE_PROJECT_NAME=' .env | cut -d'=' -f2-)
   PROJECT_NAME=${PROJECT_NAME:-d-flow}

   docker volume create "${PROJECT_NAME}_local_uploads"

   docker run --rm \
     --network "$PLANE_NET" \
     -v "${PROJECT_NAME}_local_uploads":/target \
     --entrypoint /bin/sh \
     minio/mc -c "
       mc alias set plane http://plane-minio:9000 '$PLANE_S3_KEY' '$PLANE_S3_SECRET' &&
       mc mirror --overwrite 'plane/$PLANE_BUCKET' /target
     "
   ```

4. Fix ownership on the mirrored files so the non-root `app` user inside `d-flow-api` and `worker` can both read migrated assets and write/delete future uploads inside the same workspace folders:

   ```sh
   docker compose run --rm --no-deps --user 0 --entrypoint /bin/sh api -c 'chown -R app:app /code/uploads'
   ```

5. Stop `plane-minio` again:

   ```sh
   cd /path/to/plane-app
   docker compose --env-file plane.env stop plane-minio
   ```

6. Confirm `STORAGE_MODE=local-fs` and `COMPOSE_PROFILES=db,valkey` are set in `$HOME/d-flow/.env`, and verify files landed at the volume root (expect `<workspace-uuid>/...` directories and/or `user-...` files, **not** an `uploads/` wrapper folder):

   ```sh
   docker run --rm -v "${PROJECT_NAME}_local_uploads":/target:ro alpine ls -la /target | head -n 20
   ```

### Option C: External S3 / Cloudflare R2 / DigitalOcean Spaces (`STORAGE_MODE=s3`)

No file transfer is required. Confirm in `$HOME/d-flow/.env`:

- `storage` is omitted from `COMPOSE_PROFILES` (e.g. `COMPOSE_PROFILES=db,valkey`).
- `STORAGE_MODE=s3`.
- `AWS_REGION`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_S3_BUCKET_NAME`, and `AWS_S3_ENDPOINT_URL` match your Plane configuration.

---

## Step 5: Start DFlow and Verify

### 5.1 Start the DFlow Stack

```sh
cd "$HOME/d-flow"
./dflow.sh up
```

Follow the API startup logs to verify every boot hook completes cleanly:

```sh
./dflow.sh logs api
```

On a healthy migrated database, `docker-entrypoint-api.sh` runs:

1. `wait_for_db` — connects to PostgreSQL.
2. `migrate --noinput` — confirms all migrations are already applied (`No migrations to apply.`).
3. `register_instance` — detects the existing instance row (`Instance already registered`) and updates `current_version` / `latest_version`.
4. `configure_instance` — keeps all existing `InstanceConfiguration` entries intact.
5. `create_bucket` — verifies the S3 bucket (or ensures `/code/uploads` exists in `local-fs` mode).
6. `clear_cache` & `collectstatic` — clears stale cache and starts Gunicorn.

Check that all expected containers are up:

```sh
./dflow.sh status
```

If you sit behind an external reverse proxy (Nginx, Caddy, Traefik, Cloudflare Tunnel), update its upstream target to DFlow's `APP_PORT` (default `http://127.0.0.1:8080`), ensuring `Host`, `X-Forwarded-Proto`, `X-Forwarded-For`, and WebSocket upgrades for `/live/` are forwarded.

### 5.2 Verification Checklist

Verify each area before announcing the migration complete:

- [ ] **Health check:** `curl -i "$APP_URL/api/instances/"` returns `HTTP 200`.
- [ ] **Authentication:** Existing users can sign in (all prior sessions are invalidated because Valkey starts fresh).
- [ ] **Core data:** Workspaces, projects, work items, cycles, modules, pages, comments, and activity history match Plane.
- [ ] **Existing uploads:** Avatars, workspace/project logos, inline images in work items/pages, and existing issue attachments load without 403/404 errors.
- [ ] **New uploads:** Uploading a new attachment or avatar succeeds.
- [ ] **Real-time collaboration & Spaces:** Opening a collaborative Page connects to `/live/`, and any published project Space loads under `/spaces/`.
- [ ] **God Mode (`/god-mode/`):**
  - Existing instance admins can access `/god-mode/`.
  - Previously configured SMTP and OAuth settings load cleanly (confirms `SECRET_KEY` decryption succeeded). Send a test email from `/god-mode/` if SMTP is configured.

---

## Step 6: Post-Migration Adjustments & Cleanup

### 6.1 Update Instance Name & Telemetry Preference

Because DFlow preserves the existing `instances` row during migration:

- `instance_name` may still read `"Plane Community Edition"`.
- `is_telemetry_enabled` retains whatever value Plane had (Plane defaulted to enabled, whereas fresh DFlow installs default to disabled).

Update these in `/god-mode/` (General settings), or apply both from the CLI:

```sh
cd "$HOME/d-flow"
docker compose exec api python manage.py shell -c '
from plane.license.models import Instance
inst = Instance.objects.first()
if inst:
    inst.instance_name = "DFlow Community Edition"
    inst.is_telemetry_enabled = False
    inst.save(update_fields=["instance_name", "is_telemetry_enabled"])
    print("Updated:", inst.instance_name, "telemetry:", inst.is_telemetry_enabled)
'
```

### 6.2 Rotating an Insecure `SECRET_KEY`

If your Plane instance used a placeholder key (`change-this-key-on-deployment` or `60gp0byfz2dvffa45cxl20p1scy9xbpf6d8c5y0geejgkyp1b5`), DFlow's API will log a `SECURITY: SECRET_KEY is set to a known insecure or placeholder value` critical warning.

To rotate safely to a strong random key without losing encrypted `/god-mode/` credentials:

1. Generate a new secret key:

   ```sh
   NEW_SECRET_KEY=$(openssl rand -hex 32)
   echo "$NEW_SECRET_KEY"
   ```

2. While DFlow is still running with the **old** `SECRET_KEY` in `.env`, re-encrypt all encrypted `InstanceConfiguration` rows to the new key:

   ```sh
   cd "$HOME/d-flow"
   docker compose exec -e NEW_SECRET_KEY="$NEW_SECRET_KEY" api python manage.py shell -c '
   import os
   from cryptography.fernet import Fernet
   from plane.license.models import InstanceConfiguration
   from plane.license.utils.encryption import decrypt_data, derive_key

   new_fernet = Fernet(derive_key(os.environ["NEW_SECRET_KEY"]))
   updated = 0
   for cfg in InstanceConfiguration.objects.filter(is_encrypted=True).exclude(value__isnull=True).exclude(value=""):
       plaintext = decrypt_data(cfg.value)
       if plaintext:
           cfg.value = new_fernet.encrypt(plaintext.encode()).decode()
           cfg.save(update_fields=["value"])
           updated += 1
   print(f"Re-encrypted {updated} configuration row(s).")
   '
   ```

3. Update `SECRET_KEY=` in `$HOME/d-flow/.env` with `$NEW_SECRET_KEY` and restart DFlow:

   ```sh
   ./dflow.sh up
   ```

4. Re-verify `/god-mode/` settings (existing sessions will be signed out once after key rotation).

### 6.3 Legacy Project & User Cover Images

DFlow removes the Unsplash integration and uses direct image uploads for project banners and icons. Any existing project or user cover image that stored a direct URL in `cover_image` continues to render as-is; uploading a new cover image replaces it cleanly.

### 6.4 Decommissioning Plane

Keep your stopped Plane containers, volumes, and `$MIGRATION_DIR` backup for a soaking period (for example 7–14 days). Once you are confident everything works as expected in DFlow, remove the old Plane stack and backup archive:

```sh
cd /path/to/plane-app
docker compose --env-file plane.env down -v
```

---

## Migrating to the All-In-One (AIO) Container

If you deploy DFlow with the [All-In-One container](../deployments/aio/README.md) instead of Docker Compose, the exact same migration principles apply:

1. Restore `database.sql.gz` into your external PostgreSQL database (or point `DATABASE_URL` to it).
2. Point `REDIS_URL` to your external Valkey/Redis instance (DB `0`; Celery uses DB `1` automatically).
3. Pass the same `SECRET_KEY` from Plane via `-e SECRET_KEY=...`.
4. For storage, either pass your external S3 credentials (`-e STORAGE_MODE=s3` + `AWS_*`) or mirror Plane's bucket into the volume mounted at `/app/uploads` with `-e STORAGE_MODE=local-fs`.

---

## Troubleshooting & Rollback

### Common Issues

| Symptom                                                                    | Likely Cause                                                    | Fix                                                                                                                                 |
| -------------------------------------------------------------------------- | --------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| `ERROR: role "plane" does not exist` during `psql` restore                 | `pg_dump` ran without `--no-owner --no-acl`                     | Re-run `pg_dump` with `--no-owner --no-acl` (or set `POSTGRES_USER=plane` and `POSTGRES_DB=plane` in DFlow's `.env`).               |
| SMTP / OAuth settings in `/god-mode/` are empty or fail                    | `SECRET_KEY` in DFlow `.env` does not match `plane.env`         | Copy the exact `SECRET_KEY` from `plane.env` into `.env` and run `./dflow.sh restart`, or re-enter the credentials in `/god-mode/`. |
| Old attachments or avatars return `404` / broken image                     | Bucket name mismatch, or Silo volume raw-copied into `local-fs` | Ensure `AWS_S3_BUCKET_NAME` matches Plane's bucket (`uploads`), or re-export using `mc mirror` for `STORAGE_MODE=local-fs`.         |
| Presigned upload/download URLs use `http://` behind HTTPS proxy            | `APP_URL` still set to `http://...` or proxy headers stripped   | Set `APP_URL=https://...` in `.env`, forward `Host` and `X-Forwarded-Proto`, and run `./dflow.sh up`.                               |
| Port `80`, `443`, or `8080` already in use                                 | Old Plane `proxy` container is still running                    | Run `docker compose --env-file plane.env stop` in `plane-app/` before starting DFlow.                                               |
| Critical log: `SECRET_KEY is set to a known insecure or placeholder value` | Plane used a default placeholder key                            | Follow [Rotating an Insecure `SECRET_KEY`](#rotating-an-insecure-secret_key).                                                       |

### Rolling Back to Plane

Because this procedure never modifies Plane's original Docker volumes (or database when using a cloned DB):

1. Stop DFlow:

   ```sh
   cd "$HOME/d-flow"
   ./dflow.sh down
   ```

2. Point your external reverse proxy (if any) back to Plane.
3. Start Plane again:

   ```sh
   cd /path/to/plane-app
   docker compose --env-file plane.env up -d
   ```
