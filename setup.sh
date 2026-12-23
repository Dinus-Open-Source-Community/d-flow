#!/usr/bin/env bash
# Copyright (c) 2026-present Doscom (Dinus Open Source Community) and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# DFlow development setup script
# Creates the single root .env with generated random secrets and installs workspace dependencies.
# https://github.com/Dinus-Open-Source-Community/d-flow

set -euo pipefail

GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
BOLD='\033[1m'
NC='\033[0m'

export LC_ALL=C
export LC_CTYPE=C

rand_alnum() {
    local length=$1
    dd if=/dev/urandom bs=1024 count=1 2>/dev/null | tr -dc 'A-Za-z0-9' | cut -c1-"$length"
}

rand_lower() {
    local length=$1
    dd if=/dev/urandom bs=1024 count=1 2>/dev/null | tr -dc 'a-z0-9' | cut -c1-"$length"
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

echo -e "${BOLD}${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "${BOLD}${BLUE}               DFlow - Development Environment (Doscom)              ${NC}"
echo -e "${BOLD}${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "${BOLD}Setting up your development environment...${NC}\n"

if [ ! -f "./.env.example" ]; then
    echo -e "${RED}Error: ./.env.example not found.${NC}"
    exit 1
fi

FORCE=false
if [ "${1:-}" = "--force" ]; then
    FORCE=true
fi

if [ -f "./.env" ] && [ "$FORCE" = false ]; then
    echo -e "${YELLOW}•${NC} Existing ./.env found (keeping current values; pass --force to regenerate)."
else
    cp "./.env.example" "./.env"
    set_env_var "./.env" "COMPOSE_PROJECT_NAME" "d-flow"
    set_env_var "./.env" "SECRET_KEY" "$(rand_lower 50)"
    set_env_var "./.env" "LIVE_SERVER_SECRET_KEY" "$(rand_alnum 40)"
    set_env_var "./.env" "POSTGRES_PASSWORD" "$(rand_alnum 24)"
    set_env_var "./.env" "STORAGE_SECRET_KEY" "$(rand_alnum 40)"
    echo -e "${GREEN}✓${NC} Created ./.env with generated secrets (project: d-flow)"
fi

# Activate pnpm (version pinned in package.json) and install workspace dependencies
corepack enable pnpm
pnpm install

echo -e "\n${GREEN}✓${NC} Development setup completed successfully!\n"
echo -e "${BOLD}Next steps:${NC}"
echo -e "1. Start the local backend stack: ${BOLD}docker compose -f docker-compose-local.yml up -d${NC}"
echo -e "2. Start the frontend & live dev servers: ${BOLD}pnpm dev${NC}"
echo -e "\n${GREEN}Happy coding!${NC}"
