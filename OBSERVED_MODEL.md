# YATRIQ - Third-party observed historical delay model

**Status:** implemented and evaluated locally; **not committed to Git**, and **not a live or official prediction service**.
**Model:** `observed-median-delay` 1.0.0
**Prediction status:** `observed_historical`
**Artefacts (Git-ignored):**
`data/processed/observed_release.json`,
`data/processed/observed_train_observations.json`,
`ml-service/artifacts/observed_delay_model.json`

This document describes the retrospective observed-data path. It exists to test
whether a delay model can beat simple baselines on real third-party actual
running records. It does not establish operational readiness, live tracking, or
official validation.

## 1. Source and provenance

- Dataset: [`yadavsaurabh/indian-railways-runs`](https://huggingface.co/datasets/yadavsaurabh/indian-railways-runs)
  on Hugging Face.
- Dataset card: rows were harvested from the public `live_status` cache behind
  whereismytrain.in, one request per train per day, then flattened to one row per
  scheduled stop.
- It is an independent third-party collection. It is not affiliated with or
  endorsed by whereismytrain.in or Indian Railways.
- The dataset card declares **GPL-3.0**. Raw files and the derived release are
  kept out of this repository because their redistribution terms are not being
  relied on here. The model artefact is also Git-ignored pending a licensing
  decision.
- The source publishes no exact harvest timestamp. The release therefore states
  service dates, not a live-feed window.

The corridor is Churchgate–Andheri (16 stations, Western Line, Mumbai), using the
same stable station IDs as the scheduled and synthetic releases.

## 2. What counts as an observation

Only rows with `reported == 1` and a parseable actual arrival are labels.

- A blank actual time is **absence of evidence**, not an on-time arrival.
- The source reports `0` for both on-time and early running, so the target is
  `max(0, actual arrival - scheduled arrival)`, not the source delay column.
- The origin station is excluded: it has no scheduled arrival and is not a
  prediction target.
- An observed actual must not precede the scheduled origin departure, must be
  monotonic across reported stops, must not exceed 240 minutes of delay, and
  must not add more than 120 minutes over the scheduled segment gap. Rejected
  rows are counted, not repaired or imputed.
- A run is used only when it covers the full 16-station corridor in a single
  direction. Source `seq` values are not trusted for ordering.

The resulting coverage is partial and systematically uneven. In the local
holdout, Bandra and Mahim Junction have hundreds of labels while Marine Lines,
Charni Road, and Grant Road have only a handful. The holdout is therefore not a
random sample of all corridor arrivals.

## 3. Split and training

| Item | Value |
| --- | --- |
| Training dates | `2026-01-01` to `2026-08-22` |
| Holdout dates | `2026-08-23` to `2026-08-31` |
| Training release | `whereismytrain-wr-ccg-adh-train-2026-01-01-2026-08-22` |
| Holdout release | `whereismytrain-wr-ccg-adh-holdout-2026-08-23-2026-08-31` |
| Training services | 14,611 |
| Training labels | 39,429 |
| Holdout services | 572 |
| Holdout labels | 1,638 |
| Holdout coverage | 19.09% of eligible corridor arrival events |

Features are the existing scheduled-timetable feature contract plus one
leakage-safe feature: the train's historical median delay calculated from
training rows only (leave-one-out for training rows; train-only medians for the
holdout). The model is a dependency-free L1/IRLS median regression with
ridge-style stabilisation.

## 4. Holdout results

All figures are minutes on the chronological holdout.

| Model / baseline | MAE | RMSE |
| --- | --- | --- |
| `observed-median-delay` 1.0.0 | **2.559** | **5.276** |
| Station/peak median baseline | 2.617 | 5.339 |
| Global median baseline | 2.701 | — |
| Zero-delay baseline | 2.987 | 5.897 |

The model beats the strongest simple baseline by 0.058 minutes of MAE (2.22%).
That improvement is real but small. It is not a solved problem, not a guarantee
of future accuracy, and not a prediction interval. No live positions, signalling,
weather, incidents, or operational data are used.

## 4a. Propagation and time patterns (local-only, descriptive)

`pipeline/analyse_observed.py` explores whether reported delay persists across
adjacent stops and how it varies by hour and weekday. It reads only an observed
release and rejects scheduled or synthetic input.

```sh
python -m pipeline.analyse_observed
```

It writes `data/processed/observed_patterns_report.json`, which stays Git-ignored
because it is derived from the restricted third-party source. On the local
holdout (1,638 reported delays, 572 services) it found:

| Measure | Local holdout |
| --- | --- |
| Adjacent reported pairs | 789 |
| Pearson correlation, previous vs current delay | 0.7764 |
| Median change between adjacent stops | 0.0 min |
| Delay persistence share (within 1 min of previous) | 82.89% |

These are descriptive associations on a partial, station-skewed third-party
sample. A gap caused by an unreported stop breaks the pair, so the pair set is
not the full corridor. The figures do not prove causality and are not a forecast.
No committed data or UI path depends on this report.

## 5. Serving contract

The ML service routes by the active release, never by fallback:

| Active release | Behaviour |
| --- | --- |
| Third-party observed, `predictionAvailable: true` | `/predict` returns `mode: observed_historical`, `isSimulation: false`, `isObserved: true`, the holdout release ID, and the model metrics. |
| Observed, prediction disabled or artefact mismatch | HTTP `503`; no estimate. |
| Synthetic release | `/predict` uses the simulation model only. The observed model is never used. |
| Real scheduled release | HTTP `503`; no estimate and no scheduled-time substitution. |

`GET /observed` reports observed-model availability. `GET /health` and
`GET /ready` reflect the active mode. The Express API independently re-checks
`predictionMode`, `predictionAvailable`, `releaseId`, `isSimulation`, and
`isSynthetic` before returning an estimate.

Observed responses are explicitly retrospective:

> RETROSPECTIVE HISTORICAL ESTIMATE. This model was trained on third-party
> observed Mumbai EMU data and evaluated on a later holdout. It is not a live
> prediction, an official railway record, or travel advice.

## 6. Reproduce locally

The raw CSVs are not committed. The fetcher below downloads the documented
100-train sample (about 540 MB across 100 files) into
`data/raw/whereismytrain/trains/`, which is Git-ignored. Existing complete files
are skipped, and no file is written on a failed download. The sample and the
2026-12-12 access date are part of the evaluation record; if the upstream
dataset changes, the local metrics may move.

```sh
# 0. Acquire the local-only source sample (GPL-3.0; Git-ignored)
ml-service\.venv\Scripts\python.exe -m pipeline.fetch_observed_source

# 1. Build a training release (observed labels, prediction disabled)
ml-service\.venv\Scripts\python.exe -m pipeline.build_observed_release \
  --from-date 2026-01-01 --to-date 2026-08-22 \
  --release-id whereismytrain-wr-ccg-adh-train-2026-01-01-2026-08-22 \
  --observations data/processed/observed_train_observations.json \
  --output data/processed/observed_train_release.json \
  --report data/processed/observed_train_quality_report.json

# 2. Build the holdout release
ml-service\.venv\Scripts\python.exe -m pipeline.build_observed_release \
  --from-date 2026-08-23 --to-date 2026-08-31 \
  --release-id whereismytrain-wr-ccg-adh-holdout-2026-08-23-2026-08-31 \
  --observations data/processed/observed_delay_observations.json \
  --output data/processed/observed_release.json \
  --report data/processed/observed_data_quality_report.json

# 3. Train and evaluate; write the local artefact
cd ml-service
.venv\Scripts\python.exe -m app.train_observed --trained-at 2026-12-12T00:00:00+05:30
cd ..

# 4. Rebuild the holdout release with prediction enabled
ml-service\.venv\Scripts\python.exe -m pipeline.build_observed_release \
  --from-date 2026-08-23 --to-date 2026-08-31 \
  --release-id whereismytrain-wr-ccg-adh-holdout-2026-08-23-2026-08-31 \
  --observations data/processed/observed_delay_observations.json \
  --output data/processed/observed_release.json \
  --report data/processed/observed_data_quality_report.json \
  --model-artifact ml-service/artifacts/observed_delay_model.json
```

Then start the stack against the local release (PowerShell, from the repository
root):

Optional descriptive analysis (local-only, Git-ignored output):

```sh
ml-service\.venv\Scripts\python.exe -m pipeline.analyse_observed
```

```powershell
# ML service
$env:YATRIQ_DATA_RELEASE="$PWD\data\processed\observed_release.json"
$env:YATRIQ_OBSERVED_RELEASE=$env:YATRIQ_DATA_RELEASE
$env:YATRIQ_OBSERVED_MODEL="$PWD\ml-service\artifacts\observed_delay_model.json"
ml-service\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir ml-service --port 8000

# Express API, in a second terminal
$env:DATA_RELEASE_PATH="$PWD\data\processed\observed_release.json"
npm run dev:backend
```

## 7. What this does not establish

- It does not make YATRIQ a live train tracker.
- It does not validate the source against Indian Railways records.
- It does not prove full-network or all-day coverage.
- It does not remove the licensing and redistribution blocker.
- It does not justify operational, safety, or passenger-information use.
- It does not replace the need for a field-validated observation protocol.

The committed default release is still the synthetic fixture, with
`observedEventCount: 0` and a labelled simulation-only model. Real scheduled
releases still keep `predictionAvailable: false`.
