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

-   [ ] Select one initial corridor based on dataset coverage.
-   [x] Inspect candidate dataset sources and terms.
-   [x] Confirm whether any source contains actual arrival/departure
    observations.
-   [x] Record data provenance, licence, time coverage, and geography.
-   [ ] Build a data-quality report.
-   [x] Decide whether supervised delay prediction is feasible.

**Exit condition:** documented evidence that the dataset supports the
intended target, or a documented decision to limit the project to
descriptive/simulation work.

## Phase 1 --- Data foundation

-   [x] Define canonical station and service identifiers.
-   [x] Import timetable and station metadata.
-   [ ] Import observed events if valid data is available.
-   [x] Implement cleaning and validation scripts.
-   [ ] Create PostgreSQL schema and migrations.
-   [x] Generate reproducible processed datasets.

**Exit condition:** a repeatable pipeline and traceable dataset version.

**Progress note:** identifiers, validation, and reproducible releases are
implemented for the labelled synthetic fixture; no observed events exist. The
PostgreSQL schema is delivered in Phase 5.

## Phase 2 --- Analytics baseline

-   [x] Calculate schedule and observed-delay summaries.
-   [ ] Visualise delay distributions by station, direction, and time.
-   [ ] Implement baseline predictors where valid labels exist.
-   [ ] Create chronological train/validation/test splits.
-   [ ] Document baseline metrics.

**Exit condition:** baseline results on a held-out period.

**Progress note:** scheduled service summaries (span, headway, journey time,
departures by hour) are calculated by the API. Delay summaries, baselines, and
splits remain blocked because no observed labels exist.

## Phase 3 --- First ML model

**Status: BLOCKED.** No validated actual-running labels exist, so no model is
trained. `ml-service/app/training.py` reports the blocker and rejects
scheduled or synthetic rows as targets. See
[`PHASE_4_STATUS.md`](PHASE_4_STATUS.md).

-   [ ] Train a simple regression model.
-   [ ] Compare it against baselines.
-   [ ] Analyse error by station and time bucket.
-   [ ] Save model artefact and feature schema.
-   [ ] Expose inference through FastAPI.
-   [ ] Add model version and data freshness metadata.

**Exit condition:** candidate model demonstrably improves on a baseline,
or a clear report explains why it does not.

## Phase 4 --- Web application

-   [ ] Build React application shell.
-   [ ] Add corridor/station views.
-   [ ] Add historical analytics dashboard.
-   [ ] Connect frontend to Express API.
-   [ ] Add prediction display only after validation.
-   [ ] Label all data as scheduled, observed, or predicted.

**Exit condition:** users can inspect supported data and understand its
limitations.

## Phase 5 --- Advanced analysis

-   [ ] Explore delay propagation with suitable data.
-   [ ] Add recurring congestion-pattern analysis.
-   [ ] Build a transparent corridor simulation.
-   [ ] Add what-if comparisons under documented assumptions.
-   [ ] Validate assumptions with credible railway domain expertise if
    possible.

**Exit condition:** simulation outputs are reproducible and assumptions
are visible.

## Phase 6 --- Broader coverage and deployment

-   [ ] Add another corridor only after data validation.
-   [ ] Add monitoring and model-drift checks.
-   [ ] Containerise services.
-   [ ] Deploy a non-safety-critical research prototype.
-   [ ] Review privacy, licensing, and security before public release.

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
