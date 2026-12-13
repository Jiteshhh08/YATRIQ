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
>
> **Addendum (2026-12-12, observed path):** a third-party retrospective observed
> model was evaluated and wired into the API and dashboard in local-only mode.
> It is labelled `observed_historical`, is not official or live, and stays off
> unless the active release is the matching holdout with
> `predictionAvailable: true`. The committed release is unchanged, so the
> verdict below still describes the default checkout; §4 (dashboard) and §5
> item 1 are amended by the paragraph at the end of this file.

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

- Every time is labelled scheduled on the committed release; no component infers
  delay or reliability. Simulation and local observed releases add their own
  explicit labels instead of relabelling scheduled times.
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

1. **No field-validated observed data and no operational model.** This remains
   the substantive blocker for the official path and the reason Phase 4 stays
   closed. A simulation model demonstrates the pipeline; a third-party
   retrospective observed model exists locally (holdout MAE 2.559 min, 2.22%
   better than the station/peak baseline) but is not field-validated, not live,
   and not committed. See [`OBSERVED_MODEL.md`](OBSERVED_MODEL.md).
2. **One corridor, one synthetic service date.** Not full Mumbai coverage and
   not suitable for evaluating real service quality.
3. **PostGIS is not enabled.** No spatial query exists, so adding it would be
   unused scope; add it in a new migration when station geography is queried.
4. **No production hosting/proxy configuration.** The dashboard relies on the
   Vite dev proxy; a deployment must provide `/api` routing or an explicit API
   base URL.
5. **Unavailable-state panels remain the real-data path.** `DelayPanel` still
   shows a static refusal. `PredictionPanel` is data-driven for the labelled
   simulation model, for the local observed holdout, and otherwise keeps the
   real refusal. Neither model is an operational prediction: simulation is
   labelled `SIMULATION`; observed responses are labelled `observed_historical`
   and retrospective-not-live. A field-validated model display stays blocked.
6. **PostgreSQL integration tests require Docker** and are skipped otherwise.

## 6. Recommendation

Do not train or publish a delay model from the current release. If the project
continues, the next data task is unchanged: obtain an authorised dataset with
actual arrival/departure observations for one corridor, document its
provenance and terms, and pass the record-level audit described in
`PHASE_4_STATUS.md`. Any UI or API work before that must keep the scheduled /
observed / predicted distinction intact.

## 7. Observed-path addendum (2026-12-12)

The third-party retrospective path was added after this review and does not
change the verdict for the committed release:

- **Source:** `yadavsaurabh/indian-railways-runs` (dataset card GPL-3.0), a
  Churchgate–Andheri sample of 100 train files. Raw data, derived releases, and
  the model artefact are Git-ignored; only code and documentation are committed.
- **Target:** `max(0, actual arrival - scheduled arrival)` for `reported == 1`
  stops only. Blanks are absence of evidence and are never filled with
  scheduled times.
- **Evaluation:** train `2026-01-01`–`2026-08-22`, holdout `2026-08-23`–`2026-08-31`
  (572 services, 1,638 labels, 19.09% coverage). Holdout MAE 2.559 min, RMSE
  5.276 min; station/peak baseline 2.617; zero-delay 2.987. The improvement over
  the baseline is 0.058 min (2.22%), so the model is only marginally better than
  a simple baseline.
- **Serving:** ML `/health`, `/ready`, `/observed`, and `/predict`, plus the
  Express `/analytics/delays` and `/predictions/delay`, are enabled only for the
  matching observed holdout with `predictionAvailable: true`. Responses carry
  `mode: observed_historical`, `isSimulation: false`, `isObserved: true`, and a
  retrospective-not-live notice. Real scheduled releases still return `503`.
- **Reproduction:** `python -m pipeline.fetch_observed_source`, then the build
  and training steps in [`OBSERVED_MODEL.md`](OBSERVED_MODEL.md) §6.

Remaining blocker: this dataset is not official, not live, and not
field-validated. It demonstrates an honest end-to-end retrospective evaluation;
it does not satisfy the operational prediction gate.

## 8. Completion addendum (2026-12-14)

The remaining unblocked roadmap items were implemented after the PR #3 merge:

- **Analytics:** `/api/v1/analytics/delays` now returns `byHour` and observed
  `coverage`; the Analytics tab renders a historical dashboard with hour bars,
  direction comparison, coverage, and station rows.
- **What-if:** `pipeline/scenarios.py` produces a deterministic baseline /
  5-minute / 15-minute incident report for the synthetic release only.
  `/api/v1/analytics/scenarios` serves it only when the release ID matches; the
  What-if tab renders summaries, assumptions, and station impact.
- **Observed patterns:** `pipeline/analyse_observed.py` measures adjacent-stop
  persistence and hour/weekday patterns on a local third-party observed release.
  It is descriptive, local-only, and Git-ignored.
- **Operations:** Dockerfiles for the API, ML service, and dashboard; a Compose
  stack with health checks; an offline PSI drift check
  (`pipeline/monitor_drift.py`); and [`DEPLOYMENT.md`](DEPLOYMENT.md).
- **Review:** [`SECURITY_REVIEW.md`](SECURITY_REVIEW.md) records privacy,
  licence, and security findings.

**Verdict unchanged:** this is still a scheduled-data descriptive and
simulation research prototype. Official/live prediction remains blocked by the
absence of authorised, field-validated actual-running observations. The
deployment and domain-validation checkboxes remain open, and the repository has
no root licence yet. Those are honest blockers, not unfinished code.
