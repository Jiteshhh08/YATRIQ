# YATRIQ

YATRIQ is a research prototype for railway delay intelligence on Mumbai suburban
railways. The first milestone was to verify whether suitable actual-running
observations exist. Timetable data is scheduled data and is never treated as an
actual observation or as a label for a real delay model.

## Repository status

- **Prediction: blocked.** No validated actual-running observations exist, so no
  delay model has been trained. The API returns HTTP `503` for prediction
  requests, and the ML service reports `not_ready`.
- **Current release:** a clearly labelled **synthetic scheduled** Western Line
  fixture (Churchgate to Andheri, station names only). It contains 16 stations,
  248 services, and 3,968 scheduled events for one service date
  (`2026-12-14`). It is generated, not a railway timetable.
- **Implemented:** data pipeline, processed release, Express API over a file
  release or PostgreSQL, FastAPI ML contract, and a React dashboard that
  distinguishes scheduled, observed, and predicted information and shows why
  delay analytics and predictions are unavailable.

See [`PHASE_0_AUDIT.md`](PHASE_0_AUDIT.md) for the dataset go/no-go decision,
[`PHASE_4_STATUS.md`](PHASE_4_STATUS.md) for the prediction blocker, and
[`PHASE_7_REVIEW.md`](PHASE_7_REVIEW.md) for the final repository review.

## Architecture

| Piece | Stack | Location |
| --- | --- | --- |
| Dashboard | React + Vite (JavaScript) | `frontend/` |
| Application API | Node.js + Express | `backend/` |
| ML service | Python + FastAPI | `ml-service/` |
| Data pipeline | Python + pandas | `pipeline/` |
| Database | PostgreSQL 16 | `database/migrations/` |

The API reads `data/processed/timetable_release.json` by default. Set
`DATA_SOURCE=postgres` to serve the same contract from a seeded database. Both
backends must stay behaviourally identical.

## Requirements

- Node.js 20+ and npm
- Python 3.11+ with pip
- Docker (optional; only needed for the PostgreSQL path)

## Install

```sh
npm ci
```

```sh
python -m venv ml-service/.venv
ml-service\.venv\Scripts\python.exe -m pip install -r ml-service/requirements.txt -r ml-service/requirements-dev.txt
```

`requirements-dev.txt` adds pytest and httpx for the ML/pipeline checks; runtime-only installs can skip it.

## Run

Start the API (default `http://localhost:3001`):

```sh
npm run dev:backend
```

Start the dashboard (default `http://localhost:5173`, proxies `/api` to the API):

```sh
npm run dev:frontend
```

Start the ML service (default `http://localhost:8000`):

```sh
ml-service\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir ml-service --reload --port 8000
```

Health checks: `GET /health` on both services; ML readiness is `GET /ready`.

## Database (optional)

```sh
npm run db:up        # PostgreSQL 16 via Docker Compose
npm run db:migrate   # apply database/migrations
npm run db:seed      # load the processed release
```

Then run the API with `DATA_SOURCE=postgres` (see `.env.example`). The schema
keeps scheduled events, observed events, model versions, and predictions in
separate tables; constraints prevent synthetic or scheduled rows from being
stored as observations. PostGIS is deferred until a spatial query exists. See
[`database/README.md`](database/README.md).

## Data pipeline

```sh
python -m pipeline.synthetic     # regenerate the labelled synthetic fixture
python -m pipeline.build_release # validate inputs and write data/processed/
```

Generated/processed data is reproducible and ignored by Git except for the
committed demo release. Never place a real timetable in the repository without a
documented publisher, licence, redistribution terms, coverage period, and
schema.

### Observations (needed for Phase 4)

Actual-running observations are not in the repository yet. To collect them,
follow [`OBSERVATION_PROTOCOL.md`](OBSERVATION_PROTOCOL.md), then validate:

```powershell
ml-service\.venv\Scripts\python.exe -m pipeline.ingest_observations `
  --input data/observations/western-line-2026-12-14-dadar.csv
```

Add `--timetable data/processed/timetable_release.json` to resolve
`service_id`. The committed release is synthetic, so matching is refused by
design. Observation files are Git-ignored until their terms are documented.

## Checks

```sh
npm test                            # backend API tests (node:test)
npm run test --workspace frontend   # dashboard component tests (Vitest)
npm run build                       # production dashboard build
ml-service\.venv\Scripts\python.exe -m pytest pipeline ml-service -q
```

PostgreSQL integration tests run only when `TEST_DATABASE_URL` is set:

```powershell
$env:TEST_DATABASE_URL = 'postgres://yatriq:yatriq_local_dev@127.0.0.1:5432/yatriq'
npm test
```

## Data rules

- Keep raw, processed, synthetic, scheduled, observed, and predicted data
  distinct in storage, API responses, and the UI.
- Never fill missing actual times with scheduled times or infer delays from them.
- Do not train a real-world delay model without labels derived from validated
  actual running observations, and compare against simple baselines using
  chronological or train-run-aware holdouts.
- Report MAE/RMSE in minutes, sample counts, coverage, and limitations.
- Keep secrets in environment variables. Never commit `.env`, credentials, API
  keys, or restricted datasets.

## Limitations

- No live train positions, signalling integration, or infrastructure access.
- One demo corridor, one synthetic service date; not full Mumbai coverage.
- Delay analytics are intentionally empty and predictions are refused rather
  than estimated.
- Scheduled headways describe planned service, not reliability or punctuality.
