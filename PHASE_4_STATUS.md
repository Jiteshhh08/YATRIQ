# Phase 4 — Delay Model Status

**Status:** BLOCKED. No model will be trained or served.
**Date:** 2026-12-10
**Decision owner:** Repository evidence, per `AGENTS.md` and `ML_APPROACH.md`.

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

## What is implemented instead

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

The ML service's `/predict` endpoint also returns HTTP 503 with
`predictionStatus: "unavailable"`; it never returns a fabricated estimate.

## Acceptance criteria in `PROJECT_SCOPE.md`

| Criterion | Status |
| --- | --- |
| Documented source, licence, geography, time coverage | Met for the synthetic fixture only |
| Actual observations distinguishable from scheduled | Met conceptually; no actual observations exist |
| Delay labels calculated consistently | Guarded; no labels produced |
| Chronological or train-run-grouped holdout | Not attempted |
| Baseline evaluated | Not attempted |
| ML model evaluated on same holdout | Not attempted |
| Metrics and error distributions reported | Not attempted |
| Limitations documented | Yes, in the release and this report |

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

Until then, the project remains a scheduled-data descriptive prototype. No
accuracy, delay, or live-status claim may be made.
