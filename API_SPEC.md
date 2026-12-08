# YATRIQ --- API Specification (Initial Contract)

This document defines a proposed API contract. It is not evidence that
endpoints have already been implemented. Prefix all routes with
`/api/v1`.

## 1. Conventions

-   JSON request and response bodies.
-   Timestamps use ISO 8601 with an explicit timezone.
-   Local railway display timezone: `Asia/Kolkata`.
-   Distinguish `scheduled`, `observed`, and `predicted` values in field
    names or metadata.
-   Return consistent error objects.
-   Never return an invented live position or fabricated observation.

## 2. Health

### `GET /health`

Returns API health.

Example:

``` json
{
  "status": "ok",
  "service": "yat riq-api"
}
```

### `GET /ml/health`

Backend proxy to the ML service health endpoint. Include readiness
separately from basic process health.

## 3. Network metadata

### `GET /stations`

Optional query parameters: - `routeId` - `direction`

Returns stations known to the current dataset.

### `GET /routes`

Returns corridors/routes supported by the current data release.

Every route response should indicate its coverage and data source. Do
not imply that an incomplete route list is the full Mumbai network.

## 4. Timetable

### `GET /services`

Optional query parameters: - `routeId` - `serviceDate` - `direction`

Returns services available in the selected timetable dataset.

### `GET /services/:serviceId/events`

Returns scheduled events for a service and date. If actual observations
exist, include them in separate fields.

## 5. Delay analytics

### `GET /analytics/delays`

Query parameters: - `routeId` (required) - `from` - `to` - `stationId` -
`direction` - `timeBucket`

Returns aggregate statistics only for validated observed records.

Example response:

``` json
{
  "routeId": "corridor-1",
  "dataType": "observed",
  "period": {
    "from": "2026-01-01",
    "to": "2026-01-31"
  },
  "unit": "minutes",
  "sampleCount": 0,
  "metrics": {
    "meanDelay": null,
    "medianDelay": null,
    "p90Delay": null
  }
}
```

The example uses empty values intentionally; the API must not fabricate
statistics when there are no valid observations.

## 6. Prediction

### `POST /predictions/delay`

Request:

``` json
{
  "serviceId": "service-example",
  "serviceDate": "2026-01-15",
  "targetStationId": "station-example",
  "observedContext": {
    "previousStationDelayMinutes": 4.0
  }
}
```

Response:

``` json
{
  "predictionStatus": "available",
  "target": {
    "stationId": "station-example",
    "event": "arrival"
  },
  "predictedDelayMinutes": 5.6,
  "predictedArrival": "2026-01-15T08:35:00+05:30",
  "model": {
    "name": "delay-regressor",
    "version": "0.1.0"
  },
  "dataContext": {
    "routeId": "corridor-1",
    "asOf": "2026-01-15T08:20:00+05:30"
  },
  "limitations": [
    "Prototype prediction; not an official railway update"
  ]
}
```

This is a schema illustration, not a real prediction. Production
responses must derive values from the model and source data. If the
model is not trained or input coverage is insufficient, return
`predictionStatus: "unavailable"` with a reason instead.

## 7. Error format

``` json
{
  "error": {
    "code": "INSUFFICIENT_DATA",
    "message": "Prediction cannot be generated for this service and station."
  }
}
```

Suggested HTTP statuses: - `400` invalid request. - `404` unknown
station/service/route. - `422` valid request but unsupported prediction
context. - `429` rate limit exceeded. - `500` unexpected server error. -
`503` ML service or required dependency unavailable.

## 8. API safety rules

-   Validate all IDs against database records.
-   Enforce request size and rate limits.
-   Do not expose stack traces or secrets.
-   Do not accept arbitrary model paths or SQL.
-   Do not allow public callers to trigger model training.
-   Keep prediction and observation records separate.
-   Add authentication before exposing restricted analyst functions.
