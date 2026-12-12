# YATRIQ

YATRIQ is a research prototype for railway delay intelligence on Mumbai suburban
railways. The first milestone was to verify whether suitable actual-running
observations exist. Timetable data is scheduled data and is never treated as an
actual observation or as a label for a real delay model.

## Repository status

- **Real prediction: blocked.** No validated actual-running observations exist,
  so no real delay model has been trained. Real prediction requests return HTTP
  `503`, and the ML service reports `not_ready` for real-world inference.
- **Simulation demo: available.** A clearly labelled simulation-only model shows
  the full data → training → inference → API → UI path. It is trained on
  generated delays for the synthetic release, uses scheduled features only, and
  is never applied to a real timetable release. Its metrics are not real Mumbai
  performance. See [`SIMULATION_MODEL.md`](SIMULATION_MODEL.md).
- **Current default release:** a clearly labelled **synthetic scheduled** Western
  Line fixture (Churchgate to Andheri, station names only). It contains 16
  stations, 248 services, and 3,968 scheduled events for one service date
  (`2026-12-14`). It is generated, not a railway timetable.
- **Optional local release:** a real **scheduled** Western Line timetable
  (Churchgate–Virar, 29 stations, 1,246 services, 19,962 events) can be built
  from the official Western Railway PTT 78 PDFs. It stays Git-ignored because
  the publisher has no explicit redistribution licence. Point the API at it with
  `DATA_RELEASE_PATH`; the contract is unchanged, and prediction remains
  disabled.
- **Implemented:** data pipeline, processed release, Express API over a file
  release or PostgreSQL, FastAPI ML contract, simulation-only ridge demo, and a
  React dashboard that distinguishes scheduled, observed, simulated, and
  predicted information.

See [`PHASE_0_AUDIT.md`](PHASE_0_AUDIT.md) for the dataset go/no-go decision,
[`PHASE_4_STATUS.md`](PHASE_4_STATUS.md) for the real prediction blocker,
[`SIMULATION_MODEL.md`](SIMULATION_MODEL.md) for the simulation-only demo, and
[`PHASE_7_REVIEW.md`](PHASE_7_REVIEW.md) for the final repository review.

## Architecture

| Piece | Stack | Location |
| --- | --- | --- |
| Dashboard | React + Vite (JavaScript) | `frontend/` |
| Application API | Node.js + Express | `backend/` |
| ML service | Python + FastAPI | `ml-service/` |
| Data pipeline | Python 3 (standard library; `pdfplumber` for the optional PTT import) | `pipeline/` |
| Database | PostgreSQL 16 | `database/migrations/` |

The API reads `data/processed/timetable_release.json` by default. Set
`DATA_RELEASE_PATH` to load a different processed release (for example the real
scheduled release described below), or `DATA_SOURCE=postgres` to serve the same
contract from a seeded database. Both backends must stay behaviourally
identical.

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

`requirements-dev.txt` adds pytest, httpx, and `pdfplumber` (used only by the
optional PTT importer) for the ML/pipeline checks; runtime-only installs can
skip it.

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
The ML service also exposes `GET /simulation` for the labelled simulation model
status. Real prediction stays disabled and `GET /ready` returns `503`.

## Simulation-only demo

The repository includes generated delay observations and a trained simulation
artefact so the modelling path can be exercised without inventing railway
observations:

```sh
python -m pipeline.simulation
cd ml-service
..\ml-service\.venv\Scripts\python.exe -m app.train_simulation
```

The generator refuses a real timetable release. The ML service serves the model
only for the matching synthetic release; the Express API keeps returning `503`
for real releases, and the dashboard labels the panel `SIMULATION`. Simulation
holdout errors describe recovery of the simulation, not Mumbai performance. See
[`SIMULATION_MODEL.md`](SIMULATION_MODEL.md) and
[`data/simulation/README.md`](data/simulation/README.md).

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

### Real Western Line timetable (local, Git-ignored)

The optional importer parses the official Western Railway Mumbai Suburban
Pocket Time Table 78 (w.e.f. 2026-05-01) into the same release contract:

```sh
python -m pipeline.build_wr_release
```

It reads `data/raw/wr-ptt-78/ptt78-{dn,up}-2026-05-01.pdf` and writes
`data/processed/wr_timetable_release.json`, `wr_data_quality_report.json`, and
`wr_parse_report.json`. The source PDFs and derived files are Git-ignored
because the publisher carries no explicit reuse licence; see
[`data/README.md`](data/README.md) for provenance and assumptions. To serve it:

```powershell
$env:DATA_RELEASE_PATH = 'data/processed/wr_timetable_release.json'
npm run dev:backend
```

The release remains `dataType: scheduled`: it has no actual running
observations, and the prediction endpoints still return `503`.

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
- Delay analytics are intentionally empty; no observed delays exist.
- Real prediction is refused rather than estimated. The only working prediction
  is a simulation on generated labels, and it is labelled as such.
- Scheduled headways describe planned service, not reliability or punctuality.
