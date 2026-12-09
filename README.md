# YATRIQ

YATRIQ is a research prototype for railway delay intelligence on Mumbai suburban railways. The first milestone is to verify whether suitable actual-running observations exist. Timetable data is scheduled data and cannot be used as actual observations or as labels for a real delay model.

## Repository status

This repository currently contains a minimal application scaffold. It does not include an approved railway dataset, a trained model, live train data, or a production database schema. The ML service reports not-ready until validated data and a model are provided. See the [Phase 0 dataset feasibility audit](PHASE_0_AUDIT.md) for reviewed source evidence and the current prediction go/no-go decision.

## Requirements

- Node.js and npm
- Python 3.11 or newer with pip
- PostgreSQL is not required to run the scaffold; database migrations and seeds are empty structures

## Install JavaScript dependencies

From the repository root:

```sh
npm ci
```

## Run the frontend

```sh
npm run dev:frontend
```

Vite prints the local development URL when it starts.

## Run the application API

In another terminal from the repository root:

```sh
npm run dev:backend
```

Health check: `http://localhost:3001/health`.

## Run the ML service

From the repository root:

```sh
python -m venv ml-service/.venv
```

Activate the environment (`ml-service\.venv\Scripts\Activate.ps1` in PowerShell, or `source ml-service/.venv/bin/activate` in POSIX shells), then run:

```sh
python -m pip install --require-hashes -r ml-service/requirements.lock
python -m uvicorn app.main:app --app-dir ml-service --reload --port 8000
```

Health check: `http://localhost:8000/health`. Readiness check: `http://localhost:8000/ready`.

## Build and checks

```sh
npm run build
```

No test or lint suites are configured yet. The root `.env.example` documents local port/service URL values for future integration; services currently use their documented defaults and do not load that file automatically.

## Data and database layout

- `database/migrations/`: ordered PostgreSQL migration scripts
- `database/seeds/`: non-sensitive reference seed scripts only
- `data/raw/`: licensed source files; data files are ignored by Git
- `data/processed/`: derived data; data files are ignored by Git

Keep migration files ordered and versioned. Add PostGIS only when spatial queries are needed. Do not seed invented railway services, schedules, observations, or operational data. Store raw source files only when their licence permits local storage. Keep processed data reproducible and distinct from raw, scheduled, observed, predicted, and synthetic records. Document every dataset's provenance, terms, coverage, schema, and limitations before use.

Document each dataset's provenance, terms, coverage, schema, and limitations before using it. Keep scheduled, observed, predicted, and synthetic data distinct. Never commit secrets or restricted datasets.
