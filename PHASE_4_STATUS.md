# Phase 4 — Delay Model Status

**Status:** BLOCKED for official/live prediction. A clearly labelled simulation-only demo and a local-only third-party retrospective evaluation are implemented.
**Date:** 2026-12-12
**Decision owner:** Repository evidence, per `AGENTS.md` and `ML_APPROACH.md`.

Official and live prediction stays disabled. The separate simulation path trains
and serves a model only for the labelled synthetic release. A separate local-only
path trains on third-party observed data and evaluates it on a later holdout; it
is retrospective, not official, and its data and artefacts are Git-ignored.
Neither path is evidence that an operational Mumbai delay service is ready.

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

## Third-party observed retrospective evaluation (local-only)

A real third-party dataset was also evaluated to test whether the blocker is
purely access, or whether a model can beat simple baselines when actual arrivals
are available.

- Source: `yadavsaurabh/indian-railways-runs` (GPL-3.0), an independent harvest
  from a public `live_status` cache. It is not official, not live, and not
  endorsed by Indian Railways or whereismytrain.in.
- Labels: only `reported == 1` stops with a parseable actual arrival. Blanks are
  absence of evidence, never on-time. Target is
  `max(0, actual arrival - scheduled arrival)`.
- Split: train `2026-01-01`–`2026-08-22` (39,429 labels), chronological holdout
  `2026-08-23`–`2026-08-31` (1,638 labels).
- Model: dependency-free L1/IRLS median regression with a leakage-safe
  train-only historical median delay feature.
- Result: holdout MAE 2.559 minutes versus 2.617 for the station/peak median
  baseline, 2.701 for global median, and 2.987 for zero delay. The 2.22% margin
  is real but small.
- Coverage: 19.09% of eligible holdout arrivals, strongly skewed by station.
  Marine Lines, Charni Road, and Grant Road have very few labels; Bandra and
  Mahim Junction dominate.

This does not unblock Phase 4. The dataset is not authorised or field-validated,
coverage is partial and non-random, and licensing/redistribution remains
unresolved. Raw data, derived releases, and the model artefact stay Git-ignored.
See [`OBSERVED_MODEL.md`](OBSERVED_MODEL.md).

## Why official prediction remains blocked

The simulation and the third-party retrospective model do **not** remove the
Phase 4 blocker. The committed release still has `observedEventCount: 0` and
`predictionAvailable: false`, and official prediction returns `503`. A
simulation model cannot be transferred to real operations, and a third-party
retrospective model is not an authorised live feed.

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
result described above. For the matching third-party observed holdout it returns
the retrospective `observed_historical` result described above.

## Honest conclusion

The third-party evaluation shows that a delayed-arrival model can beat simple
baselines on real observed records, but only narrowly, on a partial and uneven
sample that is not official. That is useful research evidence, not operational
readiness. Phase 4 remains blocked for official/live prediction until an
authorised, field-validated observation source is supplied.


## Acceptance criteria in `PROJECT_SCOPE.md`

| Criterion | Status |
| --- | --- |
| Documented source, licence, geography, time coverage | Met for the synthetic fixture, simulation, and local third-party observed holdout; official source still open |
| Actual observations distinguishable from scheduled | Met; observed releases are separate, and blanks are never on-time |
| Delay labels calculated consistently | Yes for simulation and third-party observed labels; no official field labels |
| Chronological or train-run-grouped holdout | Yes for simulation and third-party observed data; no official field data |
| Baseline evaluated | Yes for simulation and third-party observed data |
| ML model evaluated on same holdout | Yes for simulation and third-party observed data |
| Metrics and error distributions reported | Simulation and retrospective third-party holdout only; no official/live accuracy |
| Limitations documented | Yes, in the release, model metadata, `OBSERVED_MODEL.md`, and this report |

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
