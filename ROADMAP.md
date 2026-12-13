# YATRIQ --- Development Roadmap

## Guiding rule

Build evidence before features. The project is blocked from claiming
delay-prediction capability until a suitable dataset with actual running
observations is found and validated.

## Phase 0 --- Feasibility and data audit

**Current decision (2026-12-09): NO-GO for supervised Mumbai suburban
delay prediction.** The source and published-metadata audit found no
dataset with verified, permitted actual-running Mumbai local records
matched to a timetable version. The Phase 0 exit condition is met through
the documented fallback decision: proceed only with scheduled-data
descriptive analysis until a candidate passes record-level validation.
See [`PHASE_0_AUDIT.md`](PHASE_0_AUDIT.md). This decision does not mean
that no such data exists; it means none has been verified for this
project.

-   [x] Select one initial corridor based on dataset coverage.
-   [x] Inspect candidate dataset sources and terms.
-   [x] Confirm whether any source contains actual arrival/departure
    observations.
-   [x] Record data provenance, licence, time coverage, and geography.
-   [x] Build a data-quality report.
-   [x] Decide whether supervised delay prediction is feasible.

**Exit condition:** documented evidence that the dataset supports the
intended target, or a documented decision to limit the project to
descriptive/simulation work.

**Progress note:** the working corridor is Churchgate–Andheri (16 stations) for
the synthetic fixture and the local third-party observed holdout. A real
scheduled Churchgate–Virar release (29 stations) can be built locally. The
quality report is emitted by `pipeline/build_release.py` and committed for the
synthetic release. No official observed source has passed the record-level gate,
so official prediction remains blocked.

## Phase 1 --- Data foundation

-   [x] Define canonical station and service identifiers.
-   [x] Import timetable and station metadata.
-   [ ] Import observed events if valid data is available.
-   [x] Implement cleaning and validation scripts.
-   [x] Create PostgreSQL schema and migrations.
-   [x] Generate reproducible processed datasets.

**Exit condition:** a repeatable pipeline and traceable dataset version.

**Progress note:** identifiers, validation, and reproducible releases are
implemented. The committed release is the labelled synthetic fixture; an
optional real **scheduled** release for Churchgate–Virar (29 stations, 1,246
services) can be built locally from the official Western Railway PTT 78 PDFs.
It stays Git-ignored because redistribution terms are unclear. A third-party
**observed** holdout for Churchgate–Andheri can also be built locally from
`yadavsaurabh/indian-railways-runs` (GPL-3.0); its raw data, release, and model
artefact are Git-ignored. That source is not official and does not satisfy the
field-validation gate, so the observed-events import checkbox stays open. The
PostgreSQL schema and seed/loader are delivered in `database/migrations/` and
`backend/scripts/`, with integration tests that run when `TEST_DATABASE_URL` is
set. The database schema still has no observed seed data; observed releases are
file-mode only.

## Phase 2 --- Analytics baseline

-   [x] Calculate schedule and observed-delay summaries.
-   [x] Visualise delay distributions by station, direction, and time.
-   [x] Implement baseline predictors where valid labels exist.
-   [ ] Create chronological train/validation/test splits.
-   [x] Document baseline metrics.

**Exit condition:** baseline results on a held-out period.

**Progress note:** scheduled service summaries (span, headway, journey time,
departures by hour) are calculated by the API. Observed-delay summaries are
implemented for observed releases: the local third-party holdout populates
per-direction and per-station delay statistics, with coverage and small-sample
caveats. The committed synthetic release has no observed events, so its delay
endpoint stays explicitly empty. Chronological train and holdout splits and
documented baselines are implemented for the local third-party observed path and
the simulation; they do not satisfy the official field-validation gate. A
separate three-way validation split is not implemented because neither model
tunes hyperparameters on it; the split checkbox therefore stays open. The
dashboard now renders median delay by scheduled hour, direction comparison,
station coverage, and the station table from the observed-release endpoint.

## Phase 3 --- First ML model

**Status: BLOCKED for official/live prediction.** No field-validated
actual-running labels exist, so no official or live model is trained.
`ml-service/app/training.py` reports the blocker and rejects scheduled or
synthetic rows as real targets. A separate simulation-only model demonstrates
the pipeline on generated labels and never applies to a real release. A separate
local-only retrospective model trains on third-party observed data
(`yadavsaurabh/indian-railways-runs`, GPL-3.0) and is evaluated on a later
holdout; it is not official, not live, and its artefacts are Git-ignored. See
[`PHASE_4_STATUS.md`](PHASE_4_STATUS.md), [`SIMULATION_MODEL.md`](SIMULATION_MODEL.md),
and [`OBSERVED_MODEL.md`](OBSERVED_MODEL.md).

-   [ ] Train a simple official/field-validated regression model.
-   [x] Train a simulation-only model on generated labels.
-   [x] Train a local-only retrospective model on third-party observed labels.
-   [ ] Compare an official model against baselines.
-   [x] Compare the simulation model against zero, median, and
    station/peak baselines.
-   [x] Compare the third-party observed model against zero, global-median, and
    station/peak baselines on a chronological holdout.
-   [ ] Analyse official observed error by station and time bucket.
-   [x] Analyse third-party observed error by station and time bucket, with
    coverage caveats.
-   [x] Save and validate the simulation model artefact and feature schema.
-   [x] Save and validate the local-only observed model artefact and feature
    schema.
-   [x] Expose simulation inference through FastAPI for the synthetic
    release only.
-   [x] Expose retrospective observed inference for the matching local holdout.
-   [x] Add model version and simulation-data provenance metadata.
-   [x] Add model version and third-party observed-data provenance metadata.

**Exit condition:** candidate model demonstrably improves on a baseline,
or a clear report explains why it does not.

**Progress note (2026-12-12):** the simulation model is a dependency-free
ridge regression trained on 3,720 generated observations with a chronological,
service-grouped holdout. It improves on the zero-delay baseline. Those metrics
measure recovery of the simulation only; they are not real accuracy. The
third-party observed model is a dependency-free L1/IRLS median regression
trained on 39,429 reported actual arrivals and evaluated on 1,638 holdout rows:
MAE 2.559 minutes versus 2.617 for the station/peak baseline, a 2.22% margin.
The improvement is real but small, and the data is not official. Official
training remains blocked, and first-party observation collection is prepared but
not started.

## Phase 4 --- Web application

-   [x] Build React application shell.
-   [x] Add corridor/station views.
-   [x] Add historical analytics dashboard.
-   [x] Connect frontend to Express API.
-   [ ] Add prediction display only after validation.
-   [x] Label all data as scheduled, observed, or predicted.

**Exit condition:** users can inspect supported data and understand its
limitations.

**Progress note:** the React dashboard in `frontend/` renders release
provenance, the synthetic/scheduled/observed banner, corridor and station order,
planned departures, paginated services with scheduled events, and explicit
"not available" states for unsupported delay analytics and predictions. A
separate Prediction panel exposes the simulation-only demo for the synthetic
release, with prominent warnings and holdout metrics labelled as simulation
results. For a local third-party observed holdout it renders observed delay
statistics and a retrospective `observed_historical` estimate with holdout
metrics and a not-live warning. The Analytics tab is a historical dashboard
(mean/median/P90, coverage, by-direction, by-hour chart, by-station table), and
the What-if tab renders the synthetic scenario report. Official observed data and
an official prediction display remain blocked until field-validated labels and an
evaluated official model exist; the prediction-display checkbox stays open for
that reason.

## Phase 5 --- Advanced analysis

-   [x] Explore delay propagation with suitable data.
-   [x] Add recurring congestion-pattern analysis.
-   [x] Build a transparent corridor simulation.
-   [x] Add what-if comparisons under documented assumptions.
-   [ ] Validate assumptions with credible railway domain expertise if
    possible.

**Exit condition:** simulation outputs are reproducible and assumptions
are visible.

**Progress note:** `pipeline/analyse_observed.py` measures adjacent-stop delay
persistence and time-of-day/weekday patterns on a local third-party observed
release (descriptive only; output Git-ignored). On the local holdout it found 789
adjacent reported pairs, a 0.776 previous/current delay correlation, and 82.89%
persistence within one minute. `pipeline/scenarios.py` builds a deterministic
baseline / 5-minute / 15-minute incident comparison for the synthetic release,
and the dashboard renders it. Assumptions are visible but have **not** been
reviewed by railway domain experts, so the last checkbox stays open.

## Phase 6 --- Broader coverage and deployment

-   [ ] Add another corridor only after data validation.
-   [x] Add monitoring and model-drift checks.
-   [x] Containerise services.
-   [ ] Deploy a non-safety-critical research prototype.
-   [x] Review privacy, licensing, and security before public release.

**Progress note:** `pipeline/monitor_drift.py` is an offline PSI check for
reference/current observed delay distributions; it is not a live monitor and has
no current feed. The services have Dockerfiles and a Compose stack with health
checks. No public deployment was performed: the repository has no TLS,
authentication, CI, or root licence, so the deployment checkbox stays open. The
privacy/licence/security review is complete in
[`SECURITY_REVIEW.md`](SECURITY_REVIEW.md); it records the unresolved repository
licence and the restricted datasets. A second corridor remains gated on data
validation.

## Suggested three-person division

  -----------------------------------------------------------------------
  Role                                Main ownership
  ----------------------------------- -----------------------------------
  Person 1 --- Data/ML                Data audit, cleaning, EDA,
                                      baselines, model training and
                                      evaluation

  Person 2 --- Backend/Database       PostgreSQL schema, ingestion
                                      integration, Express API, FastAPI
                                      integration

  Person 3 --- Frontend/Integration   React dashboards, visualisations,
                                      API integration, usability and
                                      testing
  -----------------------------------------------------------------------

All members should review dataset provenance, API contracts, and final
evaluation. Avoid isolated silos: agree on station IDs, service IDs,
data schemas, and API response shapes before parallel implementation.

## What not to build first

-   Full Mumbai network coverage.
-   Live train GPS map.
-   Push notifications.
-   Complex deep learning.
-   Automatic rescheduling.
-   Railway signalling integration.
-   A polished passenger app before data feasibility is established.
