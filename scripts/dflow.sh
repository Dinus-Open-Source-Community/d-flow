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
  dflow.sh                                    Open the interactive deployment menu
  dflow.sh install                            Run the guided installer
  dflow.sh init [--app-url <url>] [--force]   Create .env with generated secrets
                [--reverse-proxy] [--port <port>]  Bind to loopback behind your proxy
                [--local-fs]                       Store uploads on local disk (skip Silo)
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

valid_port() {
    [[ $1 =~ ^[1-9][0-9]{0,4}$ ]] && (( 10#$1 <= 65535 ))
}

cmd_init() {
    local app_url="http://localhost:8080"
    local force=false reverse_proxy=false local_fs=false upstream_port=""

    while [ $# -gt 0 ]; do
        case "$1" in
            --app-url)
                app_url="${2:?--app-url requires a value}"
                shift 2
                ;;
            --reverse-proxy)
                reverse_proxy=true
                shift
                ;;
            --local-fs)
                local_fs=true
                shift
                ;;
            --port)
                upstream_port="${2:?--port requires a value}"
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

    if $reverse_proxy; then
        upstream_port=${upstream_port:-8080}
        if ! valid_port "$upstream_port"; then
            echo "Expected a proxy upstream port from 1 to 65535." >&2
            return 1
        fi
    elif [[ -n $upstream_port ]]; then
        echo "--port requires --reverse-proxy." >&2
        return 1
    fi

    if [ -f "$ENV_FILE" ] && [ "$force" = false ]; then
        echo "Error: $ENV_FILE already exists. Pass --force to overwrite." >&2
        exit 1
    fi

    local project_name="d-flow"
    umask 077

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
    if $local_fs; then
        set_env_var "$ENV_FILE" "STORAGE_MODE" "local-fs"
        set_env_var "$ENV_FILE" "COMPOSE_PROFILES" "db,valkey"
        set_env_var "$ENV_FILE" "STORAGE_SECRET_KEY" ""
    else
        set_env_var "$ENV_FILE" "STORAGE_SECRET_KEY" "$(rand_alnum 40)"
    fi

    if $reverse_proxy; then
        set_env_var "$ENV_FILE" APP_PORT "127.0.0.1:$upstream_port"
        set_env_var "$ENV_FILE" NUM_PROXIES 2
    fi
    chmod 600 "$ENV_FILE"

    echo "Initialized $ENV_FILE:"
    echo "  Project : $project_name"
    echo "  APP_URL : $app_url"
    if $local_fs; then
        echo "  Storage : local-fs (shared Docker volume, no storage container)"
    fi
    if $reverse_proxy; then
        echo "  Upstream: http://127.0.0.1:$upstream_port"
        echo "  Forward all paths, preserve Host and enable WebSocket upgrades for /live/."
        echo "  Manage HTTPS on your proxy. Verify the public URL after configuring it."
    fi
    if $local_fs; then
        echo "  Secrets : generated (SECRET_KEY, LIVE_SERVER_SECRET_KEY, POSTGRES_PASSWORD)"
    else
        echo "  Secrets : generated (SECRET_KEY, LIVE_SERVER_SECRET_KEY, POSTGRES_PASSWORD, STORAGE_SECRET_KEY)"
    fi
    echo ""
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
    local local_uploads_vol="${project_name}_local_uploads"
    local backed_up_storage=false
    if docker volume inspect "$uploads_vol" >/dev/null 2>&1; then
        echo "Backing up uploads volume (${uploads_vol})..."
        docker run --rm -v "${uploads_vol}:/data:ro" -v "$(cd "$backup_dir" && pwd):/backup" alpine \
            tar -czf /backup/uploads.tar.gz -C /data .
        backed_up_storage=true
    fi
    if docker volume inspect "$local_uploads_vol" >/dev/null 2>&1; then
        echo "Backing up local-fs uploads volume (${local_uploads_vol})..."
        docker run --rm -v "${local_uploads_vol}:/data:ro" -v "$(cd "$backup_dir" && pwd):/backup" alpine \
            tar -czf /backup/local_uploads.tar.gz -C /data .
        backed_up_storage=true
    fi
    if [ "$backed_up_storage" = false ]; then
        echo "Skipping bundled uploads backup (volumes ${uploads_vol} and ${local_uploads_vol} not found)."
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

    if [ -f "${backup_dir}/local_uploads.tar.gz" ]; then
        local local_uploads_vol="${project_name}_local_uploads"
        echo "Restoring local-fs uploads volume (${local_uploads_vol})..."
        docker volume create "$local_uploads_vol" >/dev/null
        docker run --rm -v "${local_uploads_vol}:/data" -v "$(cd "$backup_dir" && pwd):/backup:ro" alpine \
            sh -c 'rm -rf /data/* && tar -xzf /backup/local_uploads.tar.gz -C /data'
        echo "Local-fs uploads restored."
    fi

    echo "Restore complete. Start DFlow with: docker compose up -d"
}

# Reveal the Doscom mark one row at a time without moving or hiding the cursor.
print_banner() {
    local blue="" reset="" row animate=false
    if [[ -t 1 && ${TERM:-dumb} != dumb ]]; then
        if [[ -z ${NO_COLOR+x} ]]; then
            blue=$'\033[38;2;10;132;220m'
            reset=$'\033[0m'
        fi
        [[ ${DFLOW_NO_ANIMATION:-0} == 1 ]] || animate=true
    fi

    printf '\n'
    while IFS= read -r row; do
        printf '  %s%-22s%s  %s\n' "$blue" "${row%%|*}" "$reset" "${row#*|}"
        if $animate; then sleep 0.035; fi
    done <<'LOGO'
              +##%*:|
               +####*|
                #####%|
                ######|
  .*#%%########%#**+*#|  ____  _____ _
 ############*:| |  _ \|  ___| | _____      __
######%%%##%:| | | | | |_  | |/ _ \ \ /\ / /
#####*           *%#*:| | |_| |  _| | | (_) \ V  V /
#####+          :####*| |____/|_|   |_|\___/ \_/\_/
#####*           :##*|
#####+           *##*| Self-hosted edition
#####*          +####*| by Doscom
######%%%%%%%%%%#####*|
 *##################*|
  .*#%##########%#*.|
LOGO
    printf '\n'
}

check_requirements() {
    if ! command -v curl >/dev/null || ! docker compose version >/dev/null 2>&1; then
        echo "Install curl and Docker with the Compose plugin, then retry." >&2
        return 1
    fi
    if ! docker info >/dev/null 2>&1; then
        echo "Cannot reach Docker. Check that the daemon is running and your user has access." >&2
        return 1
    fi
}

fetch_manifest() {
    local file=$1 tmp
    local base="https://raw.githubusercontent.com/Dinus-Open-Source-Community/d-flow/preview/deployments/compose"
    if [[ -f $file ]]; then return; fi
    tmp=$(mktemp "./${file}.XXXXXX")
    if ! curl -fsSL --retry 2 "$base/$file" -o "$tmp" || [[ ! -s $tmp ]]; then
        rm -f "$tmp"
        echo "Could not download $file. Check your connection and retry Install." >&2
        return 1
    fi
    mv "$tmp" "$file"
}

start_interactive() {
    local url port endpoint deadline
    check_requirements
    docker compose config --quiet
    echo "Starting DFlow..."
    if ! docker compose up -d; then
        echo "Start failed. Check image access, the selected version and port availability." >&2
        echo "Run ./dflow.sh status or ./dflow.sh logs to diagnose, then retry Start." >&2
        return 1
    fi

    url=$(get_env_var APP_URL http://localhost:8080)
    port=$(get_env_var APP_PORT 8080)
    # Compose accepts a bare port or an explicit host address and port.
    case "$port" in
        0.0.0.0:*) endpoint="http://127.0.0.1:${port##*:}" ;;
        *:*) endpoint="http://$port" ;;
        *) endpoint="http://127.0.0.1:$port" ;;
    esac
    if [[ -n $(get_env_var TLS_DOMAIN) ]]; then endpoint=${url%/}; fi

    echo "Waiting for the web app and API (up to 2 minutes)..."
    deadline=$((SECONDS + 120))
    while (( SECONDS < deadline )); do
        if [[ $(curl -s --max-time 3 -o /dev/null -w '%{http_code}' "$endpoint/") == 200 ]] &&
           [[ $(curl -s --max-time 3 -o /dev/null -w '%{http_code}' "$endpoint/api/instances/") == 200 ]]; then
            printf '\nWeb and API responded at %s\n  Workspace  %s\n  Admin      %s/god-mode/\n' \
                "$endpoint" "$url" "${url%/}"
            return
        fi
        sleep 2
    done
    echo "Could not verify $endpoint. Services may still be starting. Check ./dflow.sh logs api and ./dflow.sh status." >&2
    return 1
}

install_interactive() {
    local url answer port proxy_default=n
    local -a options=()
    local label='[a-zA-Z0-9]([a-zA-Z0-9-]*[a-zA-Z0-9])?'
    if [[ -e $ENV_FILE ]]; then
        echo "$ENV_FILE already exists. Edit it to change settings, then choose Start." >&2
        return 1
    fi
    check_requirements
    printf 'Install in %s\n' "$PWD"
    while true; do
        read -r -p "Public URL [http://localhost:8080]: " url
        url=${url:-http://localhost:8080}
        url=${url%/}
        if [[ $url =~ ^https?://$label(\.$label)*(:([0-9]{1,5}))?$ ]]; then
            port=${BASH_REMATCH[5]:-80}
            if valid_port "$port"; then break; fi
        fi
        echo "Enter an HTTP or HTTPS origin without a path, e.g. https://dflow.example.com."
    done

    if [[ $url == https://* ]]; then proxy_default=y; fi
    while true; do
        read -r -p "Use your own reverse proxy (Nginx, Caddy, Traefik)? [y/n, default $proxy_default] " answer
        case "${answer:-$proxy_default}" in
            y|Y|yes|Yes|YES)
                while true; do
                    read -r -p "Local HTTP port for your proxy [8080]: " port
                    port=${port:-8080}
                    if valid_port "$port"; then break; fi
                    echo "Enter a port from 1 to 65535."
                done
                options=(--reverse-proxy --port "$port")
                echo "Public URL: $url -> http://127.0.0.1:$port"
                echo "Assuming one external proxy plus DFlow's gateway (NUM_PROXIES=2)."
                break
                ;;
            n|N|no|No|NO)
                echo "DFlow will listen on HTTP port 8080."
                if [[ $url == https://* ]]; then
                    echo "Configure built-in TLS in $ENV_FILE before starting."
                fi
                break
                ;;
            *) echo "Enter y or n." ;;
        esac
    done
    read -r -p "Create deployment files for $url? [Y/n] " answer
    case "$answer" in ""|y|Y|yes|YES) ;; *) echo "Cancelled."; return ;; esac

    echo "Preparing Compose files..."
    fetch_manifest docker-compose.yml
    fetch_manifest compose.tls.yml
    fetch_manifest .env.example
    cmd_init --app-url "$url" "${options[@]}"
    read -r -p "Start now? Choose no to edit $ENV_FILE first. [Y/n] " answer
    case "$answer" in ""|y|Y|yes|YES) start_interactive ;; *) echo "Run ./dflow.sh and choose Start when ready." ;; esac
}

menu() {
    local choice default=1
    if [[ -f $ENV_FILE ]]; then
        default=2
        printf '  Instance  %s\n' "$(get_env_var APP_URL http://localhost:8080)"
    fi
    printf '  Directory %s\n\n' "$PWD"
    cat <<'MENU'
  1) Install         5) Upgrade
  2) Start           6) View logs
  3) Stop            7) Back up data
  4) Restart         8) Status

  0) Exit

MENU
    while true; do
        read -r -p "Action [$default]: " choice
        choice=${choice:-$default}
        case "$choice" in
            0|q|Q) return ;;
            1) install_interactive; return ;;
            [2-8]) if [[ -f $ENV_FILE && -f docker-compose.yml ]]; then break; fi
                echo "Choose Install first, or run this from your deployment directory." ;;
            *) echo "Choose a number from 0 to 8." ;;
        esac
    done
    case "$choice" in
        2) start_interactive ;;
        3) main stop ;;
        4) main restart ;;
        5) main upgrade ;;
        6) main logs ;;
        7) main backup ;;
        8) main status ;;
    esac
}

main() {
    local cmd="${1:-help}"
    if [[ $# == 0 && -t 0 && -t 1 ]]; then cmd=menu; fi
    shift || true

    case "$cmd" in
        menu|install)
            if [[ ! -t 0 || ! -t 1 ]]; then
                echo "Use a terminal for guided setup, or run init and up for automation." >&2
                return 1
            fi
            print_banner
            if [[ -f docker-compose-local.yml ]]; then
                echo "This is the source checkout. For self-hosting, run:" >&2
                echo "  cd deployments/compose && ../../scripts/dflow.sh" >&2
                return 1
            fi
            if [[ $cmd == menu ]]; then menu; else install_interactive; fi
            ;;
        init)
            cmd_init "$@"
            echo "Next step: docker compose up -d"
            ;;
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
