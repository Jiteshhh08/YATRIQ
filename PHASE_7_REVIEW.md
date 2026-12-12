# Phase 7 — Final Review

**Date:** 2026-12-10
**Scope:** whole repository, after the data pipeline (Phase 3), blocked model
phase (Phase 4), database/API (Phase 5), and dashboard (Phase 6).
**Method:** read-only inspection of source, schema, tests, docs, and committed
data; rerun of all available checks; no new product claims.

> **Addendum (2026-12-12):** a separately labelled simulation-only model was
> added after this review. Real prediction remains blocked and real requests
> still return `503`; the simulation applies only to the synthetic release. The
> verdict below is unchanged. See [`SIMULATION_MODEL.md`](SIMULATION_MODEL.md).

## 1. Verdict

The repository is an honest, working **scheduled-data descriptive prototype**.
It is not a delay-prediction system and does not claim to be one. The
prediction path is blocked by missing actual-running observations, and every
layer says so explicitly:

- release metadata: `observedEventCount: 0`, `predictionAvailable: false`;
- Express API: delay analytics return an empty result, prediction returns `503`;
- ML service: `/ready` is `503` and `/predict` returns `503`;
- dashboard: synthetic banner, "NO OBSERVED EVENTS", "PREDICTION DISABLED",
  and explicit unavailable panels.

## 2. What is implemented

| Area | Evidence |
| --- | --- |
| Synthetic fixture + validation | `pipeline/`, `data/synthetic/`, committed release with checksum and quality report |
| PostgreSQL schema | `database/migrations/001`–`003`, `backend/scripts/migrate.js`, `backend/scripts/seed.js` |
| Application API | `backend/src/routes/api.js`, file store and `DATA_SOURCE=postgres` store |
| ML contract | `ml-service/app/main.py`, `schemas.py`, `training.py` readiness guard |
| Dashboard | `frontend/src/App.jsx` and components, Vitest suite |
| Documentation | `README.md`, `API_SPEC.md`, `ARCHITECTURE.md`, `DATASET_STRATEGY.md`, `ML_APPROACH.md`, phase status files |

## 3. Verification performed

| Check | Result |
| --- | --- |
| `npm test` (backend, default mode) | 20 passed; 6 Postgres tests skipped without `TEST_DATABASE_URL` |
| Backend with `TEST_DATABASE_URL` against seeded PostgreSQL 16 | 26 passed |
| `npm run test --workspace frontend` | 7 passed |
| `npm run build` | passed; bundle ≈ 247 kB JS / 14 kB CSS |
| `pytest pipeline ml-service` | 27 passed |
| Dev-server proxy → `GET /api/v1/meta` | HTTP 200, expected release id |
| `git diff --check` / secret and placeholder scan | clean |

The PostgreSQL suite covers migrations, seed counts, station order, pagination,
scheduled events with an empty observed list, scheduled summary parity with the
file store, and the `503` prediction refusal.

## 4. Findings by area

### Data integrity — pass

- Scheduled, observed, predicted, and synthetic values are separate in the
  release, API responses, database schema, and UI.
- `scheduled_events` accepts only `scheduled` / `synthetic_scheduled`;
  `observed_events` accepts only `observed`; `model_versions.data_type` is
  constrained to `observed`.
- The seed script verifies inserted service and event counts against the
  release's quality report inside one transaction.
- No real timetable, observation, or restricted dataset is committed.

### API and database — pass

- All identifiers are validated against the loaded release; no free-form SQL.
- Request bodies are limited to 64 KB, responses are `no-store`, and rate
  limiting defaults to 120 requests/minute.
- File and PostgreSQL stores return the same response shapes (covered by
  parallel test suites).
- Errors use one shape and never expose stack traces, credentials, or the ML
  service URL.

### Dashboard — pass

- Every time is labelled scheduled; no component infers delay or reliability.
- Empty/error/loading states are explicit; retry works; the API-unreachable
  state explains how to start the backend.
- Tabs, table captions, form labels, focus states, and reduced-motion handling
  are present.
- Test fixtures mirror the API contract and assert the synthetic banner, the
  empty delay result, the prediction refusal, and provenance.

### Documentation — pass with noted gaps

- `README.md` was rewritten to match the implemented state, including the
  database path, pipeline commands, and test commands.
- Stale claims (for example "no tests configured") were removed.
- Phase status files record the feasibility decision and the model blocker.

## 5. Known limitations and deferred work

1. **No observed data and no real model.** This is the only substantive blocker
   and the reason Phase 4 remains closed. A separately labelled simulation model
   exists for pipeline demonstration only.
2. **One corridor, one synthetic service date.** Not full Mumbai coverage and
   not suitable for evaluating real service quality.
3. **PostGIS is not enabled.** No spatial query exists, so adding it would be
   unused scope; add it in a new migration when station geography is queried.
4. **No production hosting/proxy configuration.** The dashboard relies on the
   Vite dev proxy; a deployment must provide `/api` routing or an explicit API
   base URL.
5. **Unavailable-state panels remain the real-data path.** `DelayPanel` still
   shows a static refusal. `PredictionPanel` is now data-driven for the labelled
   simulation model and keeps the real refusal when simulation is off. A real
   model display stays blocked until observed labels and an evaluated model
   exist.
6. **PostgreSQL integration tests require Docker** and are skipped otherwise.

## 6. Recommendation

Do not train or publish a delay model from the current release. If the project
continues, the next data task is unchanged: obtain an authorised dataset with
actual arrival/departure observations for one corridor, document its
provenance and terms, and pass the record-level audit described in
`PHASE_4_STATUS.md`. Any UI or API work before that must keep the scheduled /
observed / predicted distinction intact.
