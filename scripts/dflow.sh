#!/usr/bin/env bash
# Copyright (c) 2026-present Doscom (Dinus Open Source Community) and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# DFlow self-hosting helper CLI.
# Manages `.env` initialization (with generated secrets), service lifecycle,
# upgrades, and database/storage backups.

set -euo pipefail

export LC_ALL=C
export LC_CTYPE=C

ENV_FILE="${ENV_FILE:-.env}"

usage() {
    cat <<'EOF'
DFlow CLI — Self-Hosting Helper

Usage:
  dflow.sh init [--app-url <url>] [--force]   Create .env with generated secrets
  dflow.sh up                                 Start DFlow (docker compose up -d)
  dflow.sh down                               Stop and remove containers
  dflow.sh restart                            Restart services
  dflow.sh status                             Show service status
  dflow.sh logs [service]                     Follow logs (all services or one)
  dflow.sh upgrade                            Pull latest images and recreate services
  dflow.sh backup [output-dir]                Backup PostgreSQL + uploads volume
  dflow.sh restore <backup-dir>               Restore PostgreSQL + uploads volume
EOF
}

rand_alnum() {
    dd if=/dev/urandom bs=1024 count=1 2>/dev/null | tr -dc 'A-Za-z0-9' | cut -c1-"$1"
}

rand_lower() {
    dd if=/dev/urandom bs=1024 count=1 2>/dev/null | tr -dc 'a-z0-9' | cut -c1-"$1"
}

set_env_var() {
    local file=$1
    local key=$2
    local value=$3
    if grep -q "^${key}=" "$file"; then
        KEY="$key" VAL="$value" awk '
            index($0, ENVIRON["KEY"] "=") == 1 { print ENVIRON["KEY"] "=" ENVIRON["VAL"]; next }
            { print }
        ' "$file" > "${file}.tmp" && mv "${file}.tmp" "$file"
    else
        printf '%s=%s\n' "$key" "$value" >> "$file"
    fi
}

get_env_var() {
    local key=$1
    local default_val=${2:-}
    if [ -f "$ENV_FILE" ]; then
        local val
        val=$(grep -m1 "^${key}=" "$ENV_FILE" | cut -d'=' -f2- || true)
        if [ -n "$val" ]; then
            printf '%s' "$val"
            return
        fi
    fi
    printf '%s' "$default_val"
}

cmd_init() {
    local app_url="http://localhost:8080"
    local force=false

    while [ $# -gt 0 ]; do
        case "$1" in
            --app-url)
                app_url="${2:?--app-url requires a value}"
                shift 2
                ;;
            --force)
                force=true
                shift
                ;;
            -h|--help)
                usage
                exit 0
                ;;
            *)
                echo "Unknown option for init: $1" >&2
                exit 1
                ;;
        esac
    done

    if [ -f "$ENV_FILE" ] && [ "$force" = false ]; then
        echo "Error: $ENV_FILE already exists. Pass --force to overwrite." >&2
        exit 1
    fi

    local project_name="d-flow"

    if [ -f ".env.example" ]; then
        cp ".env.example" "$ENV_FILE"
    else
        cat > "$ENV_FILE" <<EOF
COMPOSE_PROJECT_NAME=${project_name}
APP_URL=${app_url}
SECRET_KEY=
LIVE_SERVER_SECRET_KEY=
POSTGRES_PASSWORD=
STORAGE_SECRET_KEY=
COMPOSE_PROFILES=db,valkey,storage
APP_PORT=8080
EOF
    fi

    set_env_var "$ENV_FILE" "COMPOSE_PROJECT_NAME" "$project_name"
    set_env_var "$ENV_FILE" "APP_URL" "$app_url"
    set_env_var "$ENV_FILE" "SECRET_KEY" "$(rand_lower 50)"
    set_env_var "$ENV_FILE" "LIVE_SERVER_SECRET_KEY" "$(rand_alnum 40)"
    set_env_var "$ENV_FILE" "POSTGRES_PASSWORD" "$(rand_alnum 24)"
    set_env_var "$ENV_FILE" "STORAGE_SECRET_KEY" "$(rand_alnum 40)"

    chmod 600 "$ENV_FILE"

    echo "Initialized $ENV_FILE:"
    echo "  Project : $project_name"
    echo "  APP_URL : $app_url"
    echo "  Secrets : generated (SECRET_KEY, LIVE_SERVER_SECRET_KEY, POSTGRES_PASSWORD, STORAGE_SECRET_KEY)"
    echo ""
    echo "Next step: docker compose up -d"
}

cmd_backup() {
    local timestamp backup_dir project_name pg_user pg_db
    timestamp=$(date +%Y%m%d-%H%M%S)
    backup_dir="${1:-./backups/${timestamp}}"
    project_name=$(get_env_var "COMPOSE_PROJECT_NAME" "d-flow")
    pg_user=$(get_env_var "POSTGRES_USER" "dflow")
    pg_db=$(get_env_var "POSTGRES_DB" "dflow")

    mkdir -p "$backup_dir"

    if docker compose ps --status running --services | grep -qx "db"; then
        echo "Backing up PostgreSQL database (${pg_db})..."
        docker compose exec -T db pg_dump -U "$pg_user" -d "$pg_db" --clean --if-exists | gzip > "${backup_dir}/database.sql.gz"
    else
        echo "Skipping bundled db backup (db service not running; using external database?)."
    fi

    local uploads_vol="${project_name}_uploads"
    if docker volume inspect "$uploads_vol" >/dev/null 2>&1; then
        echo "Backing up uploads volume (${uploads_vol})..."
        docker run --rm -v "${uploads_vol}:/data:ro" -v "$(cd "$backup_dir" && pwd):/backup" alpine \
            tar -czf /backup/uploads.tar.gz -C /data .
    else
        echo "Skipping bundled uploads backup (volume ${uploads_vol} not found)."
    fi

    echo "Backup complete: ${backup_dir}"
}

cmd_restore() {
    local backup_dir="${1:?Usage: dflow.sh restore <backup-dir>}"
    if [ ! -d "$backup_dir" ]; then
        echo "Error: backup directory not found: $backup_dir" >&2
        exit 1
    fi

    local project_name pg_user pg_db
    project_name=$(get_env_var "COMPOSE_PROJECT_NAME" "d-flow")
    pg_user=$(get_env_var "POSTGRES_USER" "dflow")
    pg_db=$(get_env_var "POSTGRES_DB" "dflow")

    if [ -f "${backup_dir}/database.sql.gz" ]; then
        echo "Restoring PostgreSQL database (${pg_db})..."
        docker compose up -d db
        until docker compose exec -T db pg_isready -U "$pg_user" -d "$pg_db" >/dev/null 2>&1; do
            sleep 1
        done
        gunzip -c "${backup_dir}/database.sql.gz" | docker compose exec -T db psql -U "$pg_user" -d "$pg_db" -v ON_ERROR_STOP=1 >/dev/null
        echo "Database restored."
    fi

    if [ -f "${backup_dir}/uploads.tar.gz" ]; then
        local uploads_vol="${project_name}_uploads"
        echo "Restoring uploads volume (${uploads_vol})..."
        docker volume create "$uploads_vol" >/dev/null
        docker run --rm -v "${uploads_vol}:/data" -v "$(cd "$backup_dir" && pwd):/backup:ro" alpine \
            sh -c 'rm -rf /data/* && tar -xzf /backup/uploads.tar.gz -C /data'
        echo "Uploads restored."
    fi

    echo "Restore complete. Start DFlow with: docker compose up -d"
}

main() {
    local cmd="${1:-help}"
    shift || true

    case "$cmd" in
        init)    cmd_init "$@" ;;
        up|start) docker compose up -d "$@" ;;
        down|stop) docker compose down "$@" ;;
        restart) docker compose restart "$@" ;;
        status)  docker compose ps "$@" ;;
        logs)    docker compose logs -f "$@" ;;
        upgrade) docker compose pull && docker compose up -d ;;
        backup)  cmd_backup "$@" ;;
        restore) cmd_restore "$@" ;;
        -h|--help|help) usage ;;
        *)
            echo "Unknown command: $cmd" >&2
            usage
            exit 1
            ;;
    esac
}

main "$@"
