# Chirp Developer Setup

## Prerequisites

- **Node.js** ≥ 20 (check: `node --version`)
- **Python** ≥ 3.12 (check: `python3 --version`)
- **pnpm** ≥ 9 (install: `npm install -g pnpm`)
- **moon** ≥ 2.2 (install: `npm install -g moon`)

## Setup (first time only)

```bash
# Clone and enter project
git clone <repo>
cd <project>

# Install Node dependencies
pnpm install

# Set up Python backend
cd apps/api
python3 -m venv .venv
source .venv/bin/activate  # or `.venv\Scripts\activate` on Windows
uv sync --all-extras

# Set up pre-commit hooks
cd ../..
npm install -g lefthook
lefthook install
```

## Running Tests

```bash
# All tests (backend + frontend)
moon run :test

# Backend only
cd apps/api
python -m pytest

# Frontend (client-user / client-admin)
pnpm --filter ./apps/client-user test
pnpm --filter ./apps/client-admin test
```

## Running Linting

```bash
# All lint checks
moon run :lint

# Python linting
cd apps/api && python -m ruff check .

# TypeScript linting
pnpm biome check .
```

## Building

```bash
# Full build (uses moon cache)
moon run :build

# Backend proto generation only
cd apps/api && python -m grpc_tools.protoc -I... (see proto config)
```

## Common Tasks

| Task | Command |
|------|---------|
| Run API server | `cd apps/api && source .venv/bin/activate && python -m grpc.tools.protoc -I...` |
| Run frontend | `cd apps/client-user && pnpm dev` |
| Clean build cache | `moon clean` |
| Check outdated deps | `uv pip list --outdated` (Python) / `pnpm outdated` (Node) |

## Environment

Copy `.env.example` to `.env` if needed. Default SQLite DB is `./chirp.db`.

## CI/CD

- **PR checks**: GitHub Actions runs `moon ci` on every PR
- **Pre-commit**: Lefthook runs lint/typecheck before `git commit`
- **Tests**: All tests must pass before merge
