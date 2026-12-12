# Phase 4 — Delay Model Status

**Status:** BLOCKED for real-world prediction. A clearly labelled simulation-only demo is implemented.
**Date:** 2026-12-12
**Decision owner:** Repository evidence, per `AGENTS.md` and `ML_APPROACH.md`.

Real prediction stays disabled. The separate simulation path trains and serves a
model only for the labelled synthetic release; it is not evidence that real
Mumbai delay prediction works and never applies to a real timetable release.

## Why Phase 4 is blocked

Phase 4 begins with: "Proceed only if valid actual-running labels are
available and documented." That condition is not met.

1. The Phase 0 audit concluded **NO-GO** for supervised Mumbai suburban delay
   prediction. No candidate source was verified to contain permitted,
   actual-running Mumbai local observations matched to a timetable version.
2. The only dataset in the repository is the labelled synthetic timetable
   fixture. Its release reports `observedEventCount: 0` and
   `predictionAvailable: false`.
3. Scheduled times are not observations. Converting the synthetic schedule
   into labels would fabricate a target and violate the project's data rules.

## Simulation-only demo (approved fallback)

Because a field-observation pilot is not available, the project demonstrates the
modelling path on **generated** delays:

- `pipeline/simulation.py` reads the synthetic timetable and writes
  `synthetic_simulated` observations with an explicit simulation ID, seed, and
  parameters. It refuses a real timetable release.
- `ml-service/app/train_simulation.py` trains a dependency-free ridge regression
  with a chronological, service-grouped holdout. It compares the model with
  zero-delay, global-median, and direction × peak × station baselines, and
  refuses to save an artefact that does not beat the zero-delay baseline.
- `ml-service/artifacts/simulation_delay_model.json` records the release ID,
  simulation ID, feature order, metrics, and limitations.
- `/simulation` exposes the simulation status; `/predict` returns a labelled
  simulation result **only** for the matching synthetic release.
- The Express API proxies it for the synthetic release and keeps returning
  `503 PREDICTION_UNAVAILABLE` for a real scheduled release.
- The dashboard labels the panel `SIMULATION` and warns that the output is not
  real Mumbai performance.

Simulation holdout: MAE 1.81 min, RMSE 2.37 min on 1,110 generated rows; the
zero-delay baseline is 5.38 min MAE. These figures describe recovery of the
simulation only and must not be cited as real-world accuracy. See
[`SIMULATION_MODEL.md`](SIMULATION_MODEL.md).

## Why real prediction remains blocked

The simulation does **not** remove the Phase 4 blocker. The real release still
has `observedEventCount: 0` and `predictionAvailable: false`, and real
prediction returns `503`. A simulation model cannot be transferred to real
operations because its assumptions were invented for pipeline testing.

## Real-data readiness check

`ml-service/app/training.py` is a readiness check, not a trainer. Given a JSON
record set it:

- rejects rows whose `data_type` is not a verified actual observation,
- requires `service_id`, `service_date`, `station_id`, `scheduled_arrival`,
  and `actual_arrival`,
- computes delay labels only for those rows,
- rejects timestamps without an explicit UTC offset and delays over 12 hours,
- reports counts, date range, label summary, and a sample of invalid rows,
- exits non-zero when the data cannot support training.

Run it with:

```sh
python -m app.training --input path/to/observed-records.json
```

For a real or missing release, the ML service's `/predict` endpoint returns HTTP
503 with `predictionStatus: "unavailable"`; it never returns a fabricated real
estimate. For the matching synthetic release it returns the labelled simulation
result described above.

## Acceptance criteria in `PROJECT_SCOPE.md`

| Criterion | Status |
| --- | --- |
| Documented source, licence, geography, time coverage | Met for the synthetic fixture and simulation only |
| Actual observations distinguishable from scheduled | Met conceptually; no actual observations exist |
| Delay labels calculated consistently | Simulation labels only; no real labels produced |
| Chronological or train-run-grouped holdout | Yes for simulation; not possible for real data |
| Baseline evaluated | Yes for simulation; not possible for real data |
| ML model evaluated on same holdout | Yes for simulation; not possible for real data |
| Metrics and error distributions reported | Simulation holdout only; not real-world accuracy |
| Limitations documented | Yes, in the release, simulation metadata, and this report |

## Record-level audit of the strongest candidate (2026-12-10)

The Phase 0 audit flagged the Hugging Face Indian Railways delays dataset
(`pjay-in/indian-railways-delays`, CC BY 4.0 in its metadata) as the strongest
lead. A read-only local sample was inspected on 2026-12-10; no dataset file was
committed to this repository.

- **Files inspected:** `data/2026/10/2026-10-10.parquet` (67,126 rows, 1,398
  trains, 3,000 station codes) and
  `2025-02-08_2026-02-07/2025/02/2025-02-08.parquet` (33,038 rows).
- **Schema:** train number/name, category, start date, station code, scheduled
  and actual arrival/departure, reported flags, delay minutes, run quality.
- **Result:** no Mumbai suburban local runs. Zero train numbers begin with `9`
  (the suburban numbering range) in either sample, and Churchgate (`CCG`) has
  zero rows. The Andheri (`ADH`) rows are long-distance services such as Flying
  Rani; BVI/DDR/VR/KYN rows are long-distance stops.
- **2025 partition:** the only train names containing "LOCAL" are LGL–KNJ
  services in West Bengal, not Mumbai.

Conclusion: this source cannot supply Mumbai suburban delay labels. It remains
a methodological reference only, not Phase 4 training data. Underlying NTES
redistribution permission also remains unresolved. Phase 4 stays blocked until
a first-party or authorised Mumbai observation source is supplied.

## What would unblock Phase 4
1. An authorised dataset with actual arrival/departure observations for at
   least one Mumbai suburban corridor.
2. Documented publisher, licence, commercial-use status, retrieval date,
   geography, date range, and schema.
3. A record-level audit showing station, service, direction, date, and
   timetable-version match rates, plus missingness and duplicate rates.
4. Approval recorded in `data/README.md` and `PHASE_0_AUDIT.md`.
5. A reviewed target definition and prediction cut-off, followed by baseline
   evaluation before any ML model is trained.

## Collection path prepared on 2026-12-10

Route A (first-party observation) now has tooling, but no data:

- `OBSERVATION_PROTOCOL.md` defines where to stand, what to record, clock
  discipline, the session plan, safety rules, and what not to do.
- `data/observations/observation_template.csv` is the exact CSV header.
- `pipeline/observations.py` validates observations and matches them to a
  **verified, non-synthetic** timetable release, filling `service_id` and
  `station_sequence`. It refuses a synthetic timetable.
- `pipeline/ingest_observations.py` is the CLI that writes the quality report.
- `pipeline/tests/test_observations.py` covers the validator and matcher.

Targets are recorded in `pipeline/observations.py` as `TRAINING_TARGETS`:
1,000 labelled events, 10 service dates, and 2 stations. Reaching them is a
reporting threshold, not proof of model quality; the readiness gate in
`ml-service/app/training.py` remains the final check.

Until then, the project remains a scheduled-data descriptive prototype. No
accuracy, delay, or live-status claim may be made.
