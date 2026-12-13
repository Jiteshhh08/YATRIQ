# YATRIQ --- API Specification

**Status:** implemented by the Express API in `backend/`. The committed default
release is the labelled **synthetic scheduled** Western Line fixture. A real
**scheduled** Western Line release can be loaded locally with
`DATA_RELEASE_PATH`; it uses the same contract and is still not observed data.
A local **third-party observed** holdout can also be loaded; it populates
observed events and delay analytics and may expose a retrospective
`observed_historical` model. Neither observed nor simulated output is live or
official. Real scheduled releases keep `predictionAvailable: false` and return
`503` for prediction. A clearly labelled **simulation-only** model and a
deterministic **what-if scenario report** remain available for the synthetic
release only; see sections 6 and 7,
[`OBSERVED_MODEL.md`](OBSERVED_MODEL.md), and
[`SIMULATION_MODEL.md`](SIMULATION_MODEL.md).

All routes are prefixed with `/api/v1` unless stated otherwise. JSON only.
Timestamps are ISO 8601 with an explicit offset; railway display time is
`Asia/Kolkata` (+05:30).

## 1. Conventions

- Scheduled, observed, predicted, and synthetic values are never merged in one
  field. Responses carry `dataType` and, where relevant, `observedEventCount`.
- The release-level `dataType` is `synthetic_scheduled`, `scheduled`, or
  `observed`. Observed releases set `isSynthetic: false` and use
  `mode: "observed_historical"` for retrospective prediction.
- Successful collection responses include enough metadata to tell whether a
  list is complete. The demo corridor is not the full Mumbai network.
- Errors use one shape:

```json
{
  "error": {
    "code": "UNKNOWN_SERVICE",
    "message": "Service 'X' is not in the current data release."
  }
}
```

Optional `details` may accompany validation errors.

## 2. Health

### `GET /health`

```json
{
  "status": "ok",
  "service": "yatriq-api",
  "timestamp": "2026-12-10T00:00:00.000Z"
}
```

### `GET /api/v1/ml/health`

Proxies the ML service `/health`, `/ready`, `/simulation`, and `/observed`
endpoints. Returns HTTP 200 with `reachable: false` when the ML service is down,
so the frontend can render an unavailable state instead of failing.

```json
{
  "reachable": true,
  "health": {
    "status": "ok",
    "service": "yatriq-ml-service",
    "activeMode": "simulation",
    "simulationAvailable": true,
    "observedAvailable": false
  },
  "ready": { "status": "ready", "ready": true, "mode": "simulation", "reasons": [] },
  "simulation": {
    "available": true,
    "mode": "simulation",
    "isSimulation": true,
    "releaseId": "synthetic-wr-andheri-v1-2026-12-14",
    "simulationId": "sim-andheri-delay-v1",
    "model": { "name": "simulation-ridge-delay", "version": "1.0.0" },
    "metrics": { "maeMinutes": 1.809, "rmseMinutes": 2.369, "sampleCount": 1110 },
    "notice": "SIMULATION ONLY..."
  },
  "observed": {
    "available": false,
    "mode": "observed_historical",
    "isSimulation": false,
    "isSynthetic": false,
    "reason": "No evaluated observed-model artefact is configured..."
  },
  "error": null
}
```

`simulation.available` is `true` only when a simulation artefact and the
matching synthetic release are loaded. `observed.available` is `true` only when
an evaluated observed artefact matches the active third-party observed holdout
release. `/health`, `/ready`, and `/model` reflect the active release; a real
scheduled release reports prediction unavailable.

## 3. Release metadata

### `GET /api/v1/meta`

Returns release provenance, synthetic status, counts, checksum, and limitations.

```json
{
  "releaseId": "synthetic-wr-andheri-v1-2026-12-14",
  "schemaVersion": "1.0.0",
  "dataType": "synthetic_scheduled",
  "isSynthetic": true,
  "predictionAvailable": false,
  "predictionUnavailableReason": "No validated actual-running observations are configured...",
  "observedEventCount": 0,
  "counts": {
    "rowCount": 3968,
    "serviceCount": 248,
    "stationCount": 16,
    "routeCount": 1,
    "observedEventCount": 0
  },
  "qualityStatus": "passed",
  "source": {
    "sourceId": "synthetic-wr-andheri-v1",
    "publisher": "YATRIQ project (generated fixture)",
    "licence": "Synthetic fixture generated for this repository; contains no real railway records.",
    "actualOrScheduled": "scheduled (synthetic)"
  },
  "limitations": ["..."]
}
```

An observed release uses `dataType: "observed"`, `isSynthetic: false`, a
non-zero `observedEventCount`, and a GPL-3.0 third-party `source`. When an
evaluated model matches it, metadata additionally carries
`predictionAvailable: true`, `predictionMode: "observed_historical"`,
`predictionNotice`, and a `predictionModel` summary with holdout metrics and
baselines. Without a matching artefact, `predictionAvailable` stays `false` and
`predictionUnavailableReason` explains why.

## 4. Network metadata

### `GET /api/v1/routes`

Returns routes in the release, each with a `coverageNote` and available
directions.

### `GET /api/v1/routes/:routeId/stations`

Optional `direction=up|down`. Without it, the first documented direction is
used and echoed in the response.

```json
{
  "routeId": "wr-churchgate-andheri",
  "routeName": "Western Line: Churchgate–Andheri",
  "direction": "down",
  "stationCount": 16,
  "dataType": "synthetic_scheduled",
  "stations": [
    { "stationId": "st-churchgate", "name": "Churchgate", "stationSequence": 1 }
  ]
}
```

Unknown route: `404 UNKNOWN_ROUTE`. Invalid direction: `400 INVALID_REQUEST`.

## 5. Timetable

### `GET /api/v1/services`

Query parameters:

| Parameter | Rules |
| --- | --- |
| `routeId` | Optional; unknown route is `404`. |
| `direction` | Optional; `up` or `down`. |
| `serviceDate` | Optional; `YYYY-MM-DD`. |
| `limit` | 1–200, default 50. |
| `offset` | 0–100000, default 0. |

```json
{
  "dataType": "synthetic_scheduled",
  "filters": { "routeId": null, "direction": "down", "serviceDate": null },
  "pagination": { "total": 124, "limit": 50, "offset": 0, "returned": 50, "hasMore": true },
  "services": [
    {
      "serviceId": "SYN-WR-DOWN-0001",
      "routeId": "wr-churchgate-andheri",
      "direction": "down",
      "towards": "Andheri",
      "serviceDate": "2026-12-14",
      "firstDeparture": "2026-12-14T04:10:07+05:30",
      "lastArrival": "2026-12-14T05:00:07+05:30",
      "durationMinutes": 49,
      "stationCount": 16,
      "eventCount": 16
    }
  ]
}
```

### `GET /api/v1/services/:serviceId/events`

Returns the ordered scheduled events and any observed arrivals attached to
them. For scheduled and synthetic releases, `observedEvents` is `[]` and
`observedEventCount` is `0`. For an observed release, `observedEvents` contains
only stops with a third-party reported actual arrival; missing values are not
treated as on-time.

```json
{
  "serviceId": "OBS-90001-2026-08-23",
  "dataType": "observed",
  "events": [
    {
      "stationId": "st-churchgate",
      "stationName": "Churchgate",
      "stationSequence": 1,
      "scheduledArrival": null,
      "scheduledDeparture": "2026-08-23T05:00:00+05:30",
      "dataType": "observed"
    },
    {
      "stationId": "st-marine-lines",
      "stationName": "Marine Lines",
      "stationSequence": 2,
      "scheduledArrival": "2026-08-23T05:02:00+05:30",
      "scheduledDeparture": "2026-08-23T05:03:00+05:30",
      "dataType": "observed",
      "observedArrival": "2026-08-23T05:04:00+05:30",
      "observedDelayMinutes": 2
    }
  ],
  "observedEvents": [
    {
      "stationId": "st-marine-lines",
      "stationName": "Marine Lines",
      "stationSequence": 2,
      "observedArrival": "2026-08-23T05:04:00+05:30",
      "observedDelayMinutes": 2
    }
  ],
  "observedEventCount": 1,
  "notice": "Observed arrivals are third-party historical records..."
}
```

Unknown service: `404 UNKNOWN_SERVICE`.

## 6. Analytics

### `GET /api/v1/analytics/schedule`

Query parameters: `routeId` (defaults to the first route), `direction`,
`serviceDate`.

```json
{
  "routeId": "wr-churchgate-andheri",
  "direction": "down",
  "dataType": "synthetic_scheduled",
  "unit": "minutes",
  "observedEventCount": 0,
  "metrics": {
    "sampleCount": 124,
    "firstDeparture": "2026-12-14T04:10:07+05:30",
    "lastArrival": "2026-12-14T01:26:07+05:30",
    "headwayMinutes": {
      "sampleCount": 123,
      "minMinutes": 7,
      "medianMinutes": 7,
      "meanMinutes": 7.8,
      "maxMinutes": 20
    },
    "journeyMinutes": {
      "sampleCount": 124,
      "minMinutes": 49,
      "medianMinutes": 49,
      "meanMinutes": 49,
      "maxMinutes": 49
    },
    "departuresByHour": { "04": 3, "05": 3 },
    "byDirection": {}
  },
  "limitations": [
    "Scheduled timetable only; these counts describe planned service, not delivered service."
  ]
}
```

These are planned-service statistics. They are not reliability, punctuality, or
delay metrics.

### `GET /api/v1/analytics/delays`

`routeId` is required; optional `from` and `to` are dates.

For a scheduled or synthetic release with no observed events, the endpoint
returns an explicit empty result rather than deriving delays from scheduled
times:

```json
{
  "routeId": "wr-churchgate-andheri",
  "dataType": "observed",
  "available": false,
  "sampleCount": 0,
  "observedEventCount": 0,
  "unit": "minutes",
  "period": { "from": null, "to": null },
  "metrics": { "meanDelay": null, "medianDelay": null, "p90Delay": null },
  "coverage": { "observedEvents": 0, "comparableScheduledEvents": 0, "percent": null },
  "byDirection": {
    "down": { "sampleCount": 0, "meanDelay": null, "medianDelay": null, "p90Delay": null },
    "up": { "sampleCount": 0, "meanDelay": null, "medianDelay": null, "p90Delay": null }
  },
  "byStation": [],
  "byHour": [],
  "reason": "No validated actual-running observations are configured..."
}
```

For an observed release, the endpoint summarises only stops with a reported
third-party actual arrival. Missing observations are excluded, not treated as
zero delay.

```json
{
  "routeId": "wr-churchgate-andheri",
  "dataType": "observed",
  "available": true,
  "sampleCount": 1638,
  "observedEventCount": 1638,
  "unit": "minutes",
  "period": { "from": null, "to": null },
  "metrics": { "meanDelay": 3.0, "medianDelay": 2.0, "p90Delay": 7.0 },
  "coverage": {
    "observedEvents": 1638,
    "comparableScheduledEvents": 9152,
    "percent": 17.9
  },
  "byDirection": {
    "down": { "sampleCount": 1207, "meanDelay": 3.1, "medianDelay": 2.0, "p90Delay": 7.0 },
    "up": { "sampleCount": 431, "meanDelay": 2.9, "medianDelay": 3.0, "p90Delay": 7.0 }
  },
  "byStation": [
    { "stationId": "st-bandra", "stationName": "Bandra", "sampleCount": 236, "meanDelay": 3.2, "medianDelay": 1.0, "p90Delay": 7.0 }
  ],
  "byHour": [
    { "hour": "09", "sampleCount": 240, "meanDelay": 3.8, "medianDelay": 3.0, "p90Delay": 9.0 }
  ],
  "coverageNote": "Only stops with a third-party reported observation are included...",
  "limitations": ["Third-party historical data, not an official railway record or a live feed.", "..."]
}
```

`coverage.comparableScheduledEvents` counts arrival events in the selected
scope; origins without a scheduled arrival are excluded from the denominator.
`byHour` buckets observed arrival delays by the scheduled arrival hour.
Station-level and hourly samples are uneven. Small samples are weak evidence.

### `GET /api/v1/analytics/scenarios`

Returns a committed, deterministic what-if report for the synthetic release.
`routeId` is optional; an unknown route is `404`. A real, observed, or
mismatched release returns HTTP 200 with `available: false` and a `reason`; it
never receives synthetic scenario data.

The report is generated by `python -m pipeline.scenarios` from the labelled
synthetic timetable and documented assumptions. It is not an observation, a
forecast, or evidence about Mumbai performance.

```json
{
  "available": true,
  "dataType": "synthetic_scenario",
  "isSynthetic": true,
  "isSimulation": true,
  "releaseId": "synthetic-wr-andheri-v1-2026-12-14",
  "routeId": "wr-churchgate-andheri",
  "incidentStation": { "stationId": "st-dadar", "stationName": "Dadar" },
  "parameters": {
    "baseDelayMinutes": 0.5,
    "peakExtraMinutes": 1.5,
    "carryoverRatio": 0.35,
    "maximumDelayMinutes": 60.0,
    "lateThresholdMinutes": 1.0
  },
  "scenarios": [
    {
      "scenarioId": "baseline",
      "label": "No incident",
      "summary": {
        "serviceCount": 248,
        "arrivalCount": 3720,
        "meanDelayMinutes": 1.85,
        "medianDelayMinutes": 1.6,
        "p90DelayMinutes": 3.4,
        "maxDelayMinutes": 6.2,
        "lateArrivals": 2100,
        "excessMinutes": 6882.0
      },
      "byStation": [
        { "stationId": "st-dadar", "stationName": "Dadar", "sampleCount": 248, "meanDelayMinutes": 1.9, "medianDelayMinutes": 1.7, "p90DelayMinutes": 3.4, "maxDelayMinutes": 5.8 }
      ]
    }
  ],
  "comparison": { "baselineId": "baseline", "deltas": ["..."] },
  "assumptions": ["..."],
  "limitations": ["..."],
  "notice": "Simulation only..."
}
```

## 7. Prediction

Three prediction states are kept separate: unavailable, simulation-only, and
retrospective observed-historical.

### 7.1 Official/live and real scheduled prediction — disabled

Official or live delay prediction is unavailable because no field-validated
actual-running labels or evaluated operational model artefact exist. For a real
`scheduled` release, `POST /api/v1/predictions/delay` returns HTTP `503` with
`PREDICTION_UNAVAILABLE` before calling the ML service. No estimate is
fabricated and scheduled times are never substituted for observations.

### 7.2 Simulation prediction — synthetic release only

For the committed synthetic release, the endpoint proxies the simulation model
and returns a labelled estimate. It is not an observed delay and must not be
presented as real Mumbai performance.

Request:

```json
{
  "serviceId": "SYN-WR-DOWN-0001",
  "serviceDate": "2026-12-14",
  "targetStationId": "st-dadar"
}
```

Successful response (abridged):

```json
{
  "predictionStatus": "simulation",
  "mode": "simulation",
  "isSimulation": true,
  "isSynthetic": true,
  "releaseId": "synthetic-wr-andheri-v1-2026-12-14",
  "simulationId": "sim-andheri-delay-v1",
  "target": {
    "serviceId": "SYN-WR-DOWN-0001",
    "serviceDate": "2026-12-14",
    "stationId": "st-dadar",
    "stationName": "Dadar",
    "stationSequence": 9,
    "scheduledArrival": "2026-12-14T04:35:07+05:30"
  },
  "prediction": {
    "delayMinutes": 2.8,
    "predictedArrival": "2026-12-14T04:37:55+05:30"
  },
  "model": {
    "name": "simulation-ridge-delay",
    "version": "1.0.0",
    "metrics": { "maeMinutes": 1.809, "rmseMinutes": 2.369, "sampleCount": 1110 }
  },
  "baselines": { "zeroDelayMaeMinutes": 5.375 },
  "notice": "SIMULATION ONLY...",
  "limitations": ["..."]
}
```

The Express API re-checks `isSimulation`, `isSynthetic`, and `releaseId` before
returning the result, and replaces the release identity with the active release.
It never forwards a simulation response to a real or observed release.

### 7.3 Observed-historical prediction — configured holdout only

When the active release is a third-party observed holdout with
`predictionAvailable: true` and `predictionMode: "observed_historical"`, the
endpoint proxies the observed model. The response is retrospective, not live.

```json
{
  "predictionStatus": "observed_historical",
  "mode": "observed_historical",
  "isSimulation": false,
  "isSynthetic": false,
  "isObserved": true,
  "releaseId": "whereismytrain-wr-ccg-adh-holdout-2026-08-23-2026-08-31",
  "target": {
    "serviceId": "OBS-90427-2026-08-23",
    "trainNumber": "90427",
    "serviceDate": "2026-08-23",
    "stationId": "st-andheri",
    "stationName": "Andheri",
    "stationSequence": 16,
    "scheduledArrival": "2026-08-23T06:21:00+05:30"
  },
  "prediction": {
    "delayMinutes": 2.6,
    "predictedArrival": "2026-08-23T06:23:36+05:30"
  },
  "model": {
    "name": "observed-median-delay",
    "version": "1.0.0",
    "metrics": { "maeMinutes": 2.559, "rmseMinutes": 5.276, "sampleCount": 1638 },
    "baselines": { "zeroDelay": 2.987, "stationPeakMedian": 2.617 }
  },
  "notice": "RETROSPECTIVE HISTORICAL ESTIMATE...",
  "limitations": ["..."]
}
```

The Express API rejects an observed response unless `mode` and
`predictionStatus` are `observed_historical`, `isSimulation` and `isSynthetic`
are both `false`, and the release ID matches the active holdout. An observed
release with prediction disabled returns `503`; it never falls back to the
simulation model. See [`OBSERVED_MODEL.md`](OBSERVED_MODEL.md).

Errors:

| Case | Status / code |
| --- | --- |
| Malformed body or missing field | `400 INVALID_REQUEST` |
| Unknown service | `404 UNKNOWN_SERVICE` |
| Station not on the service | `422 STATION_NOT_ON_SERVICE` |
| Unsupported service date | `422 UNSUPPORTED_SERVICE_DATE` |
| Origin station requested | `422 ORIGIN_NOT_PREDICTABLE` |
| Real scheduled release | `503 PREDICTION_UNAVAILABLE` |
| Observed release with prediction disabled | `503 PREDICTION_UNAVAILABLE` |
| ML service down | `503 ML_SERVICE_UNAVAILABLE` |
| Model/release mismatch | `503 MODEL_RELEASE_MISMATCH` |

The ML service must refuse to produce a simulation result when the active
release is missing, real, observed, or different from the release the artefact
was trained on. It must refuse an observed estimate when the artefact or release
does not match or has not been evaluated.

## 8. Status codes

| Status | Meaning |
| --- | --- |
| 200 | Success, including honest "no observations" analytics. |
| 400 | Invalid query, body, direction, or date. |
| 404 | Unknown route, service, or endpoint. |
| 413 | Request body over 64 KB. |
| 422 | Valid request but unsupported prediction context. |
| 429 | Rate limit exceeded (120 requests/minute/client by default). |
| 500 | Unexpected error; no stack trace or secret is returned. |
| 503 | ML service unavailable, real scheduled prediction disabled, observed prediction disabled or mismatched, or simulation model/release mismatch. |

## 9. Safety rules

- IDs are validated against the loaded release; no free-form SQL is accepted.
- Request bodies are limited to 64 KB; responses set `no-store`.
- Public callers cannot trigger training.
- The ML service URL and database credentials are never returned to clients.
- Scheduled, observed, and predicted records remain separate in the API and the
  PostgreSQL schema.
- Simulation predictions are accepted only for the labelled synthetic release.
  They are marked `isSimulation`/`mode: "simulation"` and never replace real or
  observed prediction availability.
- Observed-historical predictions are accepted only for the matching evaluated
  holdout. They are marked `mode: "observed_historical"`, `isSimulation: false`,
  and carry a retrospective-not-live notice. They are not official or live
  railway information.
