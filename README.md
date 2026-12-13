# YATRIQ

YATRIQ is a research prototype for railway delay intelligence on Mumbai suburban
railways. The first milestone was to verify whether suitable actual-running
observations exist. Timetable data is scheduled data and is never treated as an
actual observation or as a label for a real delay model.

## Repository status

- **Official or live prediction: blocked.** No field-validated, official
  actual-running observations exist. Real scheduled releases return HTTP `503`
  for prediction, and the ML service reports real-world inference as unavailable.
- **Third-party retrospective observed model: local-only.** A separate research
  path trains on an independent GPL-3.0 dataset of Mumbai EMU actual arrivals and
  is evaluated on a later holdout. It is labelled `observed_historical`, is not
  live or official, and its artefacts stay Git-ignored. The model's MAE margin
  over the strongest simple baseline is real but small (2.559 vs 2.617 minutes).
  See [`OBSERVED_MODEL.md`](OBSERVED_MODEL.md).
- **Simulation demo: available.** A clearly labelled simulation-only model shows
  the full data → training → inference → API → UI path. It is trained on
  generated delays for the synthetic release, uses scheduled features only, and
  is never applied to a real timetable release. Its metrics are not real Mumbai
  performance. See [`SIMULATION_MODEL.md`](SIMULATION_MODEL.md).
- **What-if scenarios: synthetic only.** A deterministic corridor scenario
  report compares a no-incident baseline with 5- and 15-minute incidents under
  documented assumptions. It is served only for the synthetic release and is
  never attached to a real timetable. See `pipeline/scenarios.py` and
  [`data/README.md`](data/README.md).
- **Container run: available.** `docker compose up --build` runs the dashboard,
  API, ML service, and optional database with health checks. This is a local
  research stack, not a production deployment. See [`DEPLOYMENT.md`](DEPLOYMENT.md)
  and [`SECURITY_REVIEW.md`](SECURITY_REVIEW.md).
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
  release or PostgreSQL, FastAPI ML contract, simulation-only ridge demo,
  deterministic what-if scenarios, offline delay-drift check, container stack,
  and a React dashboard that distinguishes scheduled, observed, simulated, and
  predicted information. Official/live prediction remains blocked.

See [`PHASE_0_AUDIT.md`](PHASE_0_AUDIT.md) for the dataset go/no-go decision,
[`PHASE_4_STATUS.md`](PHASE_4_STATUS.md) for the official/live prediction
blocker, [`OBSERVED_MODEL.md`](OBSERVED_MODEL.md) for the third-party
retrospective path, [`SIMULATION_MODEL.md`](SIMULATION_MODEL.md) for the
simulation-only demo, [`PHASE_7_REVIEW.md`](PHASE_7_REVIEW.md) for the final
repository review, [`DEPLOYMENT.md`](DEPLOYMENT.md) for the container runbook,
and [`SECURITY_REVIEW.md`](SECURITY_REVIEW.md) for the privacy, licence, and
security review.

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
The ML service exposes `GET /simulation` for the labelled simulation model and
`GET /observed` for the retrospective observed model. `/health`, `/ready`, and
`/model` reflect the active release: synthetic releases use the simulation model,
a configured observed holdout uses the observed model, and real scheduled
releases report prediction unavailable.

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

## What-if corridor scenarios (synthetic only)

The scenario builder replays the synthetic timetable under documented
assumptions and compares a no-incident baseline with 5- and 15-minute incidents:

```sh
python -m pipeline.scenarios
```

It writes `data/processed/scenario_report.json` (kept in the repository for the
synthetic release) and refuses any real release. The dashboard **What-if** tab shows the
scenario summaries, documented assumptions, and station impact. The API exposes
the same report at `/api/v1/analytics/scenarios` and returns `available: false`
for real or observed releases. These are assumption-driven illustrations, not
observations or forecasts.

## Offline drift check

`pipeline/monitor_drift.py` compares a reference and a current observed delay
distribution and reports the Population Stability Index (PSI):

```sh
python -m pipeline.monitor_drift --reference reference.json --current current.json
```

It reads a numeric field such as `arrivalDelayMinutes` from JSON row arrays and
exits `2` on a significant shift. It is an offline helper, not a live monitor,
and it requires real current observations; none are configured in the committed
release.

## Retrospective observed model (local-only)

`pipeline/observed.py` builds an observed release from the independent
`yadavsaurabh/indian-railways-runs` dataset. Only `reported == 1` stops with a
parseable actual arrival become labels; blanks are never treated as on-time. The
raw data and derived release stay out of Git because the dataset card declares
GPL-3.0 and redistribution is not being relied on.

`ml-service/app/train_observed.py` trains a dependency-free median regression on
`2026-01-01`–`2026-08-22` and evaluates on `2026-08-23`–`2026-08-31`. On the
local holdout (1,638 labels), MAE is 2.559 minutes versus 2.617 for the
station/peak baseline and 2.987 for zero delay. The improvement is only 2.22%.

To reproduce it, first fetch the local-only source sample, then follow the build
and training steps in [`OBSERVED_MODEL.md`](OBSERVED_MODEL.md):

```powershell
ml-service\.venv\Scripts\python.exe -m pipeline.fetch_observed_source
```

The ML service and Express API expose this path only when the active release is
the matching observed holdout with `predictionAvailable: true`. Responses are
marked `mode: observed_historical`, `isSimulation: false`, and carry a
retrospective-not-live notice. Real scheduled releases still return `503`. See
[`OBSERVED_MODEL.md`](OBSERVED_MODEL.md) for source, cleaning rules, evaluation,
commands, and limitations.

## Containers (optional)

```sh
docker compose up --build
```

The dashboard is then at `http://localhost:8080`, proxying `/api` to the API
container. The API and ML service expose health checks, and the API waits for the
ML container. This is a local research stack with no authentication or TLS; do
not expose it publicly. See [`DEPLOYMENT.md`](DEPLOYMENT.md).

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

Validated field observations are not in the repository. To collect them, follow
[`OBSERVATION_PROTOCOL.md`](OBSERVATION_PROTOCOL.md), then validate:

```powershell
ml-service\.venv\Scripts\python.exe -m pipeline.ingest_observations `
  --input data/observations/western-line-2026-12-14-dadar.csv
```

Add `--timetable data/processed/timetable_release.json` to resolve
`service_id`. The committed release is synthetic, so matching is refused by
design. Observation files are Git-ignored until their terms are documented.

A third-party observed holdout can be built locally with
`pipeline.fetch_observed_source` and `pipeline.build_observed_release` for
retrospective evaluation. It is not official, not live, and not committed. See
[`OBSERVED_MODEL.md`](OBSERVED_MODEL.md).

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
- The committed release has no observed delays, so its delay analytics are
  intentionally empty. A local third-party observed holdout can populate them,
  but coverage is partial, uneven, and not official.
- Real scheduled prediction is refused rather than estimated. The only committed
  prediction path is a simulation on generated labels, and it is labelled as
  such; the optional observed path is retrospective and local-only.
- What-if scenarios are deterministic illustrations of documented assumptions,
  not forecasts, event frequencies, or evidence about real incidents.
- The drift check is offline and has no live input; it cannot detect drift until
  current observed delays are collected.
- Scheduled headways describe planned service, not reliability or punctuality.
