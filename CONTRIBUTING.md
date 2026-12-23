# Contributing to DFlow

DFlow welcomes focused bug reports, feature proposals, documentation improvements, and
code contributions. This repository is an independent fork of Plane maintained by
Doscom (Dinus Open Source Community); contribute here when the change concerns DFlow
or its fork-specific behavior.

## Before opening an issue

Search [existing DFlow issues](https://github.com/Dinus-Open-Source-Community/d-flow/issues) first. For a
bug report, include:

- the branch or commit you tested;
- deployment type and relevant environment details;
- minimal reproduction steps;
- expected and actual behavior;
- relevant logs or screenshots with secrets removed.

Use [GitHub Private Vulnerability Reporting](https://github.com/Dinus-Open-Source-Community/d-flow/security/advisories/new)
instead of a public issue for security vulnerabilities. See [SECURITY.md](SECURITY.md).

If the behavior reproduces on an unmodified Plane build and does not involve DFlow,
report it to [upstream Plane](https://github.com/makeplane/plane) instead. When
uncertain, open a DFlow issue and explain what you tested.

## Development setup

### Requirements

- Docker Engine with Docker Compose
- Node.js 22.22.0 or newer (pinned in `.node-version` and `.mise.toml`)
- Corepack (`corepack enable pnpm`; version pinned in `package.json`)
- Python 3.12 and [uv](https://docs.astral.sh/uv/) (only needed to run the API outside Docker)
- At least 12 GB of RAM recommended

Set up the repository:

```sh
git clone https://github.com/Dinus-Open-Source-Community/d-flow.git
cd d-flow
./setup.sh
```

Start local infrastructure and application development servers:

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

Register the instance administrator at <http://localhost:3001/god-mode/>, then sign in
at <http://localhost:3000>.

## Making changes

- Branch from the current `preview` branch.
- Keep fork-specific backend code isolated from upstream Django apps and frontend code
  in the community-edition overlay whenever possible.
- Record every necessary edit to an upstream-owned file in the core-touch ledger in
  [FORK.md](FORK.md).
- Preserve existing upstream copyright headers (`COPYRIGHT.txt`) on upstream files,
  including ones you modify. Use the Doscom copyright header for new fork-authored
  files as described in [FORK.md](FORK.md) and [COPYRIGHT_CHECK.md](COPYRIGHT_CHECK.md).
- Use Conventional Commit messages (`type(scope): message`).
- Add unit tests for behavior changes.
- If you add a Django migration, generate it with `uv run python manage.py makemigrations`
  and commit the updated `apps/api/migrations_lockfile.txt` with it (see
  [AGENTS.md](AGENTS.md#migrations)).
- If you touch translation files under `packages/i18n`, keep every locale in sync and
  verify with `pnpm --filter=@plane/i18n sync:check`.

## Checks

Run repository checks before submitting a pull request:

```sh
pnpm check
```

Useful targeted commands include:

```sh
pnpm check:lint
pnpm check:types
pnpm turbo run <command> --filter=<package>
```

For backend changes, run Ruff in `apps/api` (`uv run ruff check .`) and the Django test
suite via Docker Compose (see [`apps/api/tests/RUNNING_TESTS.md`](apps/api/tests/RUNNING_TESTS.md)):

```sh
docker compose -f docker-compose-test.yml up --build --abort-on-container-exit --exit-code-from api-tests
```

## Pull requests

Open pull requests against `preview`. Fill in the pull request template with the
user-visible outcome, screenshots for UI changes, test evidence, and any upstream-owned
files touched. Keep unrelated changes in separate pull requests.

By participating, you agree to follow the project's [Code of Conduct](CODE_OF_CONDUCT.md).
