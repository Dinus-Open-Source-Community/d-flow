<p align="center">
  <a href="./LICENSE.txt"><img src="https://img.shields.io/badge/license-AGPL--3.0-blue.svg" alt="License: AGPL-3.0" /></a>
  <a href="https://github.com/Dinus-Open-Source-Community/d-flow/issues"><img src="https://img.shields.io/badge/contributions-welcome-brightgreen.svg" alt="Contributions welcome" /></a>
</p>

# DFlow

Simplicity-first, self-hosted project management by **Doscom (Dinus Open Source Community)**.

DFlow is built for small-to-medium organizations and communities that want a
straightforward, low-overhead project management platform with fewer infrastructure
dependencies and high maintainability.

## Project origins

This project is an independent, community-driven fork of
[Plane](https://github.com/makeplane/plane), originally developed by Plane Software,
Inc. and its contributors.

DFlow has been modified and independently maintained by Doscom (Dinus Open Source
Community) since November 2026, with the goal of building an accessible, simplified,
and community-oriented open-source project management platform.

We acknowledge and appreciate the work of the original Plane developers and
contributors.

## Independence

> [!IMPORTANT]
> This project is independently developed and maintained by Doscom (Dinus Open Source
> Community). It is not affiliated with, endorsed by, or officially supported by Plane
> Software, Inc.
>
> "Plane" and the Plane logo are trademarks of Plane Software, Inc.

## Self-hosting quick start

Deploy DFlow with Docker Compose (8 containers from 4 prebuilt images, single `.env` with 5 required variables, bundled or external PostgreSQL/Valkey/S3 via `COMPOSE_PROFILES`, and single-port HTTP `:8080` or optional Caddy Auto-TLS):

Run the interactive installer in a new directory with Bash, curl and Docker Compose.

```sh
mkdir d-flow && cd d-flow
curl -fsSLO https://raw.githubusercontent.com/Dinus-Open-Source-Community/d-flow/preview/scripts/dflow.sh
chmod +x dflow.sh
./dflow.sh
```

- **Docker Compose (recommended):** [deployments/compose/README.md](deployments/compose/README.md)
- **All-In-One container (optional):** [deployments/aio/README.md](deployments/aio/README.md)
- **Migrating from Plane CE:** [docs/migrating-from-plane.md](docs/migrating-from-plane.md)
- **Architecture & env design:** [docs/deployment-design.md](docs/deployment-design.md)

## Development quick start

### Requirements

- Docker Engine with Docker Compose (`docker-compose-local.yml` runs the API, worker+beat,
  Postgres, Valkey, and S3-compatible object storage from the single root `.env`)
- Node.js 22.22.0 or newer (pinned in `.node-version` and `.mise.toml`)
- Corepack (`corepack enable pnpm`; version pinned in `package.json`)
- Python 3.12 and [uv](https://docs.astral.sh/uv/) (only needed to run the API outside Docker)
- At least 12 GB of RAM recommended for the complete local stack

Clone the repository and prepare the single root `.env` + workspace dependencies:

```sh
git clone https://github.com/Dinus-Open-Source-Community/d-flow.git
cd d-flow
./setup.sh
```

Start the local infrastructure, then start the application development servers:

```sh
docker compose -f docker-compose-local.yml up -d
pnpm dev
```

Local services after startup:

- Web: <http://localhost:3000>
- Admin (God mode): <http://localhost:3001/god-mode/>
- Space: <http://localhost:3002>
- Live: <http://localhost:3100>
- API: <http://localhost:8000>

For repository commands, testing expectations, and the contribution workflow, see
[CONTRIBUTING.md](CONTRIBUTING.md) and [AGENTS.md](AGENTS.md).

## Fork architecture and upstream relationship

DFlow prioritizes simplicity over feature completeness, keeps fork-specific changes
auditable, and tracks every edit to upstream-owned files in a core-touch ledger.

- [FORK.md](FORK.md) documents the fork vision, architectural principles, upstream
  synchronization workflow, copyright-header policy, and core-touch ledger.
- [UPSTREAM_BASE.json](UPSTREAM_BASE.json) records the exact upstream Plane commit and
  version baseline currently incorporated into DFlow.

For Plane itself, Plane Cloud, or upstream documentation, visit the
[Plane repository](https://github.com/makeplane/plane). Issues caused by DFlow should
be reported to [DFlow Issues](https://github.com/Dinus-Open-Source-Community/d-flow/issues) rather than
upstream Plane.

## Participate

- Read [CONTRIBUTING.md](CONTRIBUTING.md) before opening an issue or pull request.
- Report bugs and propose features in [DFlow Issues](https://github.com/Dinus-Open-Source-Community/d-flow/issues).
- Report security vulnerabilities privately according to [SECURITY.md](SECURITY.md).
- Follow the [Code of Conduct](CODE_OF_CONDUCT.md) in all project spaces.

## License

This project is licensed under the GNU Affero General Public License v3.0 (`AGPL-3.0-only`).

- Original work © 2023–present Plane Software, Inc. and contributors.
- Modifications © 2026–present Doscom (Dinus Open Source Community) and contributors.

See [LICENSE.txt](./LICENSE.txt) and [COPYRIGHT.txt](./COPYRIGHT.txt) for details.
