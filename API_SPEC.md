# YATRIQ --- API Specification

**Status:** implemented by the Express API in `backend/`. The committed default
release is the labelled **synthetic scheduled** Western Line fixture. A real
**scheduled** Western Line release can be loaded locally with
`DATA_RELEASE_PATH`; it uses the same contract and is still not observed data.
There are no observed events, so delay analytics are empty and **real**
predictions return `503`. A clearly labelled **simulation-only** model is
available for the synthetic release only; see section 7 and
[`SIMULATION_MODEL.md`](SIMULATION_MODEL.md).

All routes are prefixed with `/api/v1` unless stated otherwise. JSON only.
Timestamps are ISO 8601 with an explicit offset; railway display time is
`Asia/Kolkata` (+05:30).

## 1. Conventions

- Scheduled, observed, predicted, and synthetic values are never merged in one
  field. Responses carry `dataType` and, where relevant, `observedEventCount`.
- The release-level `dataType` is `synthetic_scheduled` or `scheduled`.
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

Proxies the ML service `/health`, `/ready`, and `/simulation` endpoints. Returns
HTTP 200 with `reachable: false` when the ML service is down, so the frontend can
render an unavailable state instead of failing.

```json
{
  "reachable": true,
  "health": { "status": "ok", "service": "yatriq-ml-service", "simulationAvailable": true },
  "ready": { "status": "not_ready", "ready": false, "reasons": ["..."] },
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
  "error": null
}
```

`simulation.available` is `true` only when a simulation artefact and the
matching synthetic release are loaded. A real release reports
`available: false`, and this does not change `ready`. Real prediction stays
disabled.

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

Returns the ordered scheduled events. `observedEvents` is always `[]` and
`observedEventCount` is `0` until validated observations exist.

```json
{
  "serviceId": "SYN-WR-DOWN-0001",
  "dataType": "synthetic_scheduled",
  "events": [
    {
      "stationId": "st-churchgate",
      "stationName": "Churchgate",
      "stationSequence": 1,
      "scheduledArrival": null,
      "scheduledDeparture": "2026-12-14T04:10:07+05:30",
      "dataType": "synthetic_scheduled"
    }
  ],
  "observedEvents": [],
  "observedEventCount": 0,
  "notice": "These are scheduled times only..."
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

Because no observed events exist, the endpoint returns an explicit empty result
rather than deriving delays from scheduled times:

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
  "reason": "No validated actual-running observations are configured..."
}
```

## 7. Prediction

Two prediction modes are kept separate.

### 7.1 Real prediction — disabled

Real-world delay prediction is unavailable because no validated actual-running
labels or evaluated real model artefact exist. For a real `scheduled` release,
`POST /api/v1/predictions/delay` returns HTTP `503` with
`PREDICTION_UNAVAILABLE` before calling the ML service. No estimate is
fabricated.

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

The Express API re-checks `isSimulation` and `releaseId` before returning the
result, and replaces the release identity with the active release. It never
forwards a simulation response to a real release.

Errors:

| Case | Status / code |
| --- | --- |
| Malformed body or missing field | `400 INVALID_REQUEST` |
| Unknown service | `404 UNKNOWN_SERVICE` |
| Station not on the service | `422 STATION_NOT_ON_SERVICE` |
| Unsupported service date | `422 UNSUPPORTED_SERVICE_DATE` |
| Real release | `503 PREDICTION_UNAVAILABLE` |
| ML service down | `503 ML_SERVICE_UNAVAILABLE` |
| Model/release mismatch | `503 MODEL_RELEASE_MISMATCH` |

The ML service must refuse to produce a simulation result when the active
release is missing, real, or different from the release the artefact was
trained on.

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
| 503 | ML service unavailable, real prediction disabled, or simulation model/release mismatch. |

## 9. Safety rules

- IDs are validated against the loaded release; no free-form SQL is accepted.
- Request bodies are limited to 64 KB; responses set `no-store`.
- Public callers cannot trigger training.
- The ML service URL and database credentials are never returned to clients.
- Scheduled, observed, and predicted records remain separate in the API and the
  PostgreSQL schema.
- Simulation predictions are accepted only for the labelled synthetic release.
  They are marked `isSimulation`/`mode: "simulation"` and never replace real
  prediction availability.
