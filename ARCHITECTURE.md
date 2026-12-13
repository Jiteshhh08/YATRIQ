# YATRIQ --- System Architecture

## 1. Architectural objective

Build a modular research prototype that separates: 1. Passenger/analyst
user interface. 2. Application API and business logic. 3. Data storage
and ingestion. 4. Python-based analytics and ML. 5. Offline evaluation
and simulation.

The architecture is intentionally conservative. It does not assume
access to railway control systems, train GPS feeds, signalling data, or
a complete operational data API.

## 2. High-level architecture

``` mermaid
flowchart TD
    U[Passenger / Analyst] --> FE[React Web App]
    FE --> API[Node.js + Express API]
    API --> DB[(PostgreSQL + PostGIS)]
    API --> ML[Python FastAPI ML Service]
    ML --> DB
    ING[Dataset Ingestion Jobs] --> DB
    ING --> RAW[Raw / Processed Dataset Storage]
    DB --> ANA[Offline Analytics & Evaluation]
    ANA --> ML
    ANA --> SIM[What-if Simulation Module]
    SIM --> DB
```

## 3. Component responsibilities

### 3.1 Frontend --- React + JavaScript

Responsibilities: - Passenger-facing corridor and station views. -
Scheduled versus estimated arrival display, only where prediction
quality is validated. - Historical delay charts and disruption
summaries. - Analyst dashboard for station/section/time-based
analysis. - Clear labelling of scheduled, observed, and predicted
values. - Display model timestamp, confidence/uncertainty where
available, and data freshness.

The frontend must not calculate or fabricate predictions. It requests
results from the backend.

### 3.2 Backend --- Node.js + Express

Responsibilities: - REST API for users and frontend. - Input validation
and request handling. - Authentication/authorisation if accounts are
introduced. - Querying PostgreSQL. - Calling the ML service. - Caching
suitable read-heavy responses. - Logging, rate limiting, and API error
handling.

The backend owns application workflows. It does not duplicate
model-training logic. It serves the committed deterministic what-if report only
for the matching synthetic release and returns `available: false` for any other
release.

### 3.3 ML service --- Python + FastAPI

Responsibilities: - Load a versioned, pre-trained model. - Validate
inference input. - Generate delay estimates. - Return model version and
prediction metadata. - Provide health and model-readiness endpoints. -
Keep training and evaluation as separate offline jobs.

Initial model scope: estimate delay at a target station/section for a
train run, using only features that are available at prediction time.

Real prediction remains disabled until field-validated observed labels exist. A
separate simulation-only artefact may be loaded for the labelled synthetic
release; every such response is marked `isSimulation` and the service refuses a
real or mismatched release. A third-party observed holdout may load a
retrospective artefact; every such response is marked
`mode: observed_historical` and `isObserved`, and the service refuses a
scheduled, synthetic, or mismatched release. See
[`SIMULATION_MODEL.md`](SIMULATION_MODEL.md) and
[`OBSERVED_MODEL.md`](OBSERVED_MODEL.md).

### 3.4 Database --- PostgreSQL

Responsibilities: - Store station and route metadata. - Store timetable
versions. - Store observed train-running events when a credible source
exists. - Store cleaned feature records and prediction outputs. -
Support geographic queries for stations and route segments.

The PostgreSQL schema is implemented in `database/migrations/`. The API can
read either a versioned processed release file (default, no infrastructure) or
the seeded database (`DATA_SOURCE=postgres`). PostGIS is deferred until a
station-geography query is actually implemented; it does not replace railway
topology or operational constraints.

### 3.5 Data ingestion and processing

Responsibilities: - Download/import approved source data. - Preserve
immutable raw copies where licence permits. - Validate schema and
units. - Standardise station identifiers and timestamps. - Detect
duplicate, missing, impossible, and inconsistent records. - Produce
versioned processed datasets and data-quality reports.

Ingestion should be repeatable. Manual spreadsheet edits must not become
an undocumented part of the pipeline. The optional `pipeline/wr_ptt.py`
importer handles the published station-by-train Western Railway PTT layout and
records every excluded column in a parse report instead of guessing missing
cells.

Two additional offline jobs support analysis and operations:

- `pipeline/scenarios.py` replays the synthetic timetable under documented
  incident assumptions and writes a deterministic comparison.
- `pipeline/analyse_observed.py` measures adjacent-stop persistence and
  hour/weekday patterns on a local observed release; and
  `pipeline/monitor_drift.py` compares reference/current observed delay
  distributions with PSI. Both require real observed input and are not live
  monitors.

## 4. Data flow

### Offline training flow

1.  Import source files into raw storage.
2.  Validate provenance, licence, schema, and coverage.
3.  Clean and normalise station, route, train, date, and time fields.
4.  Join observed running events to the relevant timetable version.
5.  Derive delay labels and prediction-time features.
6.  Split chronologically or by train-run groups.
7.  Train baseline models and candidate models.
8.  Evaluate on untouched holdout data.
9.  Register model artefact, feature schema, metrics, and training-data
    version.
10. Deploy only a model that beats the baseline and passes data-quality
    checks.

### Prediction request flow

1.  Frontend requests an estimate for a train run and target station.
2.  Express validates the request and loads required context.
3.  Express sends the feature payload to FastAPI.
4.  FastAPI validates feature schema and loads the selected model.
5.  Model returns predicted delay and metadata.
6.  Express stores or caches the result and returns it to the frontend.
7.  UI labels the result as a prediction, not an observed live location.

## 5. Suggested database entities

The schema below is conceptual. Exact columns and keys must be finalised
after inspecting the selected datasets.

  -----------------------------------------------------------------------
  Entity                              Purpose
  ----------------------------------- -----------------------------------
  `stations`                          Canonical station identity, name,
                                      coordinates

  `routes`                            Named corridor or route grouping

  `route_stations`                    Ordered station membership and
                                      direction

  `train_services`                    Service identity and service
                                      attributes

  `timetable_versions`                Source and validity period of a
                                      timetable

  `scheduled_events`                  Planned arrival/departure events

  `observed_events`                   Actual observed arrival/departure
                                      events

  `dataset_sources`                   Source URL, publisher, licence,
                                      retrieval date

  `data_quality_reports`              Validation outcomes and known
                                      limitations

  `model_versions`                    Model version, metrics, feature
                                      schema, artefact reference

  `predictions`                       Predicted delay, target event,
                                      model version, created time
  -----------------------------------------------------------------------

Use stable source identifiers where available. Do not rely on station
names as unique keys; spelling and naming variants are common.

## 6. API/service boundary

-   React communicates only with the Express API.
-   Express communicates with PostgreSQL and FastAPI.
-   FastAPI may read approved model artefacts and, if needed, read
    feature data through a controlled interface.
-   Training jobs are not triggered by public prediction requests.
-   The ML service must not expose database credentials or internal
    infrastructure to the browser.

See [`API_SPEC.md`](API_SPEC.md).

## 7. Deployment topology

### Local development

-   React dev server.
-   Express API.
-   FastAPI ML service.
-   PostgreSQL/PostGIS.
-   Docker Compose: `db` for shared infrastructure, plus optional `ml`,
    `backend`, and `frontend` containers with health checks. The default API
    container serves the file release; the database path remains optional. See
    [`DEPLOYMENT.md`](DEPLOYMENT.md).

### Later deployment

Deploy each service independently only when the prototype needs it. Keep
secrets in environment variables or a secrets manager. Do not commit
`.env` files, credentials, private datasets, or model files with unclear
redistribution rights.

## 8. Non-functional requirements

-   Reproducible data processing and model training.
-   Traceability from prediction to model version and dataset version.
-   Explicit separation of observed, scheduled, and predicted data.
-   Graceful behaviour when data or ML service is unavailable.
-   No fabricated live status.
-   Basic audit logs for analyst actions and simulation runs.
-   Access control for any non-public data.
-   No safety-critical integration.

## 9. Architecture decisions

  -----------------------------------------------------------------------
  Decision                            Reason
  ----------------------------------- -----------------------------------
  React + JavaScript                  Matches the team's chosen frontend
                                      stack

  Express as primary API              Keeps application workflows in one
                                      backend

  FastAPI for ML                      Isolates Python model dependencies
                                      and inference

  File release + PostgreSQL           Lets the demo run with no
                                      infrastructure while keeping the
                                      versioned schema as the production
                                      path

  PostgreSQL/PostGIS                  Relational integrity plus spatial
                                      queries; PostGIS added when used

  Offline model training              Avoids unpredictable training
                                      during user requests

  One corridor first                  Makes data quality and model
                                      validation manageable

  Simulation-only optimisation        Avoids unsafe claims or operational
                                      control
  -----------------------------------------------------------------------

## 10. Known architecture risks

1.  **No actual-running data:** without actual arrival/departure
    observations, supervised delay prediction cannot be honestly trained
    or evaluated.
2.  **Identity matching:** train numbers, service IDs, station names,
    and timetable versions may not align across sources.
3.  **Incomplete network topology:** map geometry alone does not
    describe track direction, platform constraints, blocks, or
    signalling.
4.  **Data freshness:** static datasets cannot support live updates.
5.  **Model drift:** service patterns and timetables change. An offline PSI
    helper exists, but live monitoring and retraining require valid new
    observations; neither is configured.
