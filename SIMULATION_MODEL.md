# YATRIQ — Simulation-only delay model

**Status:** implemented demo, simulation only.
**Model:** `simulation-ridge-delay` 1.0.0
**Trained:** 2026-12-12
**Artefact:** `ml-service/artifacts/simulation_delay_model.json`

This document describes the **simulation-only** prediction path. It exists so
the data → training → inference → API → UI pipeline can be exercised end to
end without inventing railway observations.

It is **not** a real-world Mumbai delay model. Its metrics measure how well it
recovers the simulation that generated its labels. They must never be quoted as
real accuracy, punctuality, or reliability.

## 1. Why a simulation exists

The Phase 0 audit returned **NO-GO** for supervised Mumbai suburban delay
prediction because no permitted, validated actual-running observations were
found. Real prediction remains blocked: the committed release has
`observedEventCount: 0` and `predictionAvailable: false`.

The project owner cannot run a field-observation pilot. The approved fallback
is a clearly separated simulation demo:

- the synthetic timetable stays labelled `synthetic_scheduled`;
- the generated delays are labelled `synthetic_simulated`;
- the trained model is labelled `isSimulation: true`;
- every prediction response carries `mode: "simulation"` and a plain-language
  warning;
- a real timetable release never receives a simulation prediction.

## 2. Data

Source: `pipeline/simulation.py` over the committed synthetic fixture.

| Property | Value |
| --- | --- |
| Simulation ID | `sim-andheri-delay-v1` |
| Seed | `20261212` |
| Generator version | `1.0.0` |
| Observations | 3,720 arrival rows |
| Services | 248 synthetic services |
| Stations | 16 |
| Target | `arrivalDelayMinutes = actualArrival - scheduledArrival` |
| Simulated mean delay | 5.32 min |
| Simulated range | -2.0 to 19.8 min |
| Data type | `synthetic_simulated` |

The generator combines a base delay, a morning/evening peak extra, growth with
station progress, a direction effect, carry-over from the previous station, a
per-service bias, occasional decaying incidents, and per-event Gaussian noise.
It clips delays to `-2.0` to `45.0` minutes. These parameter values are
illustrative assumptions for pipeline testing, not estimates from Mumbai
operations.

The observations file is reproducible and Git-ignored. The small metadata file
and the trained artefact are committed. See
[`data/simulation/README.md`](data/simulation/README.md).

## 3. Features

The model uses only information available from the **scheduled timetable** at
prediction time. It does not use live positions, signalling, weather, or actual
delays from the same run.

Shared contract: `ml-service/app/features.py`.

- station sequence, station progress, and progress squared;
- cyclic scheduled time-of-day (`sin`/`cos`);
- peak, morning-peak, and evening-peak indicators;
- direction indicator;
- scheduled dwell, segment run time, and service duration;
- station count;
- peak × progress, morning × progress, evening × progress;
- terminus indicator;
- one-hot station-sequence indicators and peak × station indicators.

The feature order is fixed in `FEATURE_NAMES`. Training and inference build the
vector from the same function. The loaded artefact must declare the same
ordered feature names; a mismatch is a configuration error, not something to
silently reorder.

## 4. Training and holdout

The trainer is `ml-service/app/train_simulation.py`. It uses only the Python
standard library (no numpy, pandas, or scikit-learn) because those packages are
not part of the current service environment.

- Standardise features using training means and standard deviations.
- Fit ridge regression with penalty `1.0` by solving the normal equations.
- Split **chronologically by each service's first scheduled arrival**, with all
  rows from one service kept on one side. This avoids leakage between train and
  holdout.
- Train on 70% of services; hold out 30%.
- Compare against three baselines on the same holdout:
  - zero delay (scheduled arrival);
  - global training median;
  - median by direction × peak × station sequence.
- Refuse to save an artefact if the model does not beat the zero-delay
  baseline.

## 5. Simulation holdout results

These numbers describe the simulation only.

| Model / baseline | MAE (min) | RMSE (min) | Median AE (min) | Samples |
| --- | --- | --- | --- | --- |
| Ridge model | **1.809** | **2.369** | 1.443 | 1,110 |
| Zero delay | 5.375 | 6.332 | 4.900 | 1,110 |
| Global median | 2.764 | 3.469 | 2.300 | 1,110 |
| Direction × peak × station median | 1.844 | 2.415 | 1.500 | 1,110 |

Split: 174 training services (2,610 rows), 74 holdout services (1,110 rows).
Mean signed error on the holdout is -0.21 minutes; p90 absolute error is 3.79
minutes.

The ridge model's margin over the strongest simple baseline (direction × peak ×
station median) is small: about 0.035 minutes MAE. That is expected for a
simulation built from smooth effects plus noise. It is not evidence of real
railway predictability.

## 6. Artefact contract

`simulation_delay_model.json` contains:

- `modelName`, `modelVersion`, `modelType`, `trainedAt`;
- `predictionStatus: "simulation"`, `isSimulation: true`, `isSynthetic: true`;
- `releaseId` and `trainingDataVersion` (the simulation ID);
- `target` and `targetDefinition`;
- ordered `features` with mean, scale, and coefficient;
- `intercept`, `penalty`, and `predictionClipMinutes`;
- the full evaluation block (split, model train/test, baselines, coverage);
- `simulationMetadata` copied from the generator metadata;
- `limitations` and the simulation notice.

`simulation_delay_report.json` contains the evaluation block alone for quick
inspection.

## 7. Service and API behaviour

ML service (`ml-service/app/main.py`):

| Endpoint | Behaviour |
| --- | --- |
| `GET /health` | `status: ok`; `simulationAvailable` boolean. |
| `GET /ready` | HTTP 503: real prediction remains `not_ready`; includes `simulationReady`. |
| `GET /model` | `predictionAvailable: false`; includes the simulation status separately. |
| `GET /simulation` | Simulation model status, metrics, baselines, limitations. |
| `POST /predict` | 200 with a labelled simulation result for the synthetic release; 503 for a real/missing release or when model and release do not match. |

Express API:

- `POST /api/v1/predictions/delay` proxies `/predict` only when the active
  release is synthetic.
- It re-checks `isSimulation` and `releaseId`, and overwrites the response's
  release identity with the active release.
- It returns `503 PREDICTION_UNAVAILABLE` for a real release before calling the
  ML service.
- `/api/v1/ml/health` includes the ML service `/simulation` status.

Successful response shape (abridged):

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
    "scheduledArrival": "2026-12-14T04:35:07+05:30"
  },
  "prediction": {
    "delayMinutes": 2.8,
    "predictedArrival": "2026-12-14T04:37:55+05:30"
  },
  "model": { "name": "simulation-ridge-delay", "version": "1.0.0" },
  "notice": "SIMULATION ONLY..."
}
```

The frontend labels the panel `SIMULATION`, warns that it is not real Mumbai
performance, shows one decimal minute, and repeats that holdout errors describe
simulated rows only.

## 8. Reproduce

```sh
python -m pipeline.synthetic
python -m pipeline.build_release
python -m pipeline.simulation
cd ml-service
..\ml-service\.venv\Scripts\python.exe -m app.train_simulation
```

Checks:

```sh
ml-service\.venv\Scripts\python.exe -m pytest pipeline ml-service -q
npm test
npm run test --workspace frontend
npm run build
```

## 9. Limitations and guardrails

- The simulation's assumptions were not estimated from Mumbai operations.
- One synthetic corridor and one generated service day.
- Scheduled features only; no live positions, signalling, or weather.
- No calibrated uncertainty interval; the UI does not show one.
- The model does not establish that real delay prediction is feasible.
- Do not use the output for travel, operations, safety, or passenger
  information.
- Do not present simulation metrics as real-world accuracy.
- Do not enable this path for a real timetable release.
- Real prediction requires validated actual-running labels, a chronological or
  train-run-aware evaluation, and a reviewed model artefact. Until then the
  release stays `predictionAvailable: false` and real prediction returns 503.
