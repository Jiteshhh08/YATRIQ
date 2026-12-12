# YATRIQ --- Machine Learning Approach

## 1. First ML objective

Predict a train service's delay at a future station on one selected
Mumbai suburban corridor.

Do not begin with a complex deep-learning model. First prove that the
available data supports a meaningful prediction task.

## 2. Target definition

For a target station event:

`target_delay_minutes = actual_arrival_time - scheduled_arrival_time`

The target must be computed from verified actual and scheduled
observations matched to the correct timetable version. Define how early
arrivals, cancellations, missing events, and midnight crossings are
handled.

## 3. Baselines

Evaluate simple baselines before advanced models: 1. Zero-delay baseline
(scheduled arrival). 2. Historical mean delay for a comparable
station/time bucket. 3. Historical median delay for a comparable
station/time bucket. 4. Previous-station delay carry-forward, only if
that observation is available at prediction time.

A complex model that cannot beat a sensible baseline has not
demonstrated value.

## 4. Candidate models

Start with: - Linear Regression or Ridge Regression. - Random Forest
Regressor. - Gradient boosting regressor (for example,
HistGradientBoostingRegressor).

Choose models based on dataset size and quality. Avoid deep learning
unless the amount and structure of valid data justify it.

## 5. Candidate features

Potential features, subject to source availability: - Station sequence
index. - Direction. - Scheduled time of day. - Day of week. - Month or
season. - Scheduled running time from origin / previous station. -
Scheduled dwell time. - Delay observed at a previous station. -
Historical delay statistics computed from past records only. - Weather
context, only with valid time/location alignment.

Do not assume platform, block occupancy, signalling, rake circulation,
or train GPS data exists. Those are operational inputs that may be
unavailable.

## 6. Train/test strategy

Prefer chronological evaluation: - Earlier period: training. - Later
period: validation. - Most recent held-out period: final test.

If the same train run generates multiple station records, group records
carefully so leakage between train and test is prevented. Fit
preprocessing steps only on training data.

## 7. Metrics

Report: - MAE in minutes (primary). - RMSE in minutes (penalises large
errors). - Median absolute error. - Mean signed error (bias). - Error
distribution and prediction coverage.

Break down performance by station, direction, time-of-day, and delay
band when sample size supports it. Include sample counts so small groups
are not over-interpreted.

## 8. Uncertainty and abstention

A prediction should not be shown when required inputs are missing,
outside the model's training coverage, or too stale. In later
iterations, provide prediction intervals or uncertainty bands if they
can be calibrated and validated.

Never display false precision such as `08:42:17` when the model's
uncertainty is several minutes.

## 9. Model artefact and reproducibility

For each model version, save: - Model file. - Feature names and expected
types. - Training dataset version. - Training date. - Code / commit
version. - Validation and test metrics. - Known limitations. - Supported
corridor and date range.

The inference service must reject incompatible feature payloads rather
than silently reordering or guessing fields.

## 10. Delay propagation --- later phase

Only attempt propagation analysis after the basic delay target is
validated. A credible propagation model needs suitable temporal and
service-interaction data. Correlation between two delayed trains is not
proof that one caused the other.

Initially describe associations and simulated scenarios, not causal
claims.

## 11. Optimisation --- later phase

Optimisation is not simply sorting trains by predicted delay. A
realistic railway model may need: - Track and direction topology. -
Headway and separation constraints. - Platform and route conflicts. -
Dwell and running-time constraints. - Service priorities. -
Rolling-stock / rake circulation. - Maintenance blocks and operational
restrictions.

These constraints may not be available in public data. Therefore, any
initial optimisation must be a transparent toy or corridor simulation
with explicitly stated assumptions. It must not be represented as an
operationally valid railway schedule.

## 12. Simulation-only demonstration track

Because the real target is blocked, the repository includes a separate
simulation path. It is a pipeline demonstration, not a substitute for validated
data.

- Generated labels come from `pipeline/simulation.py` over the labelled
  synthetic timetable. Every row is `synthetic_simulated` and `isSimulation`.
- The model uses scheduled features only and is a dependency-free ridge
  regression. Training and inference share the order in
  `ml-service/app/features.py`.
- The holdout is chronological and grouped by service, so one train run never
  appears on both sides. Baselines are zero delay, global median, and direction
  × peak × station median.
- The artefact, API response, and UI all carry explicit simulation labels. The
  real release keeps `predictionAvailable: false`.
- Simulation metrics describe recovery of the simulation. They are not evidence
  of Mumbai predictability and must not be reported as real accuracy.

Details and current holdout numbers are in
[`SIMULATION_MODEL.md`](SIMULATION_MODEL.md). The real Phase 4 gate in sections
1–9 is unchanged.

## 13. Third-party observed historical track

A separate research path uses a real third-party observed dataset to test whether
a model can beat simple baselines. It does not satisfy the field-validation gate
and is not live.

- Source: `yadavsaurabh/indian-railways-runs` (GPL-3.0), an independent
  collection from a public `live_status` cache, not an official railway feed.
- Labels: only stops with `reported == 1` and a parseable actual arrival. Blank
  actuals are absence of evidence. Target is
  `max(0, actual arrival - scheduled arrival)`.
- Cleaning: the origin is excluded; actuals must not precede the scheduled origin
  departure, must be monotonic, and must pass delay and segment-jump guards.
  Rejected values are counted, not imputed.
- Split: train `2026-01-01`–`2026-08-22`, chronological holdout
  `2026-08-23`–`2026-08-31`. Train medians are computed from training rows only
  (leave-one-out inside training), so the holdout feature is leakage-safe.
- Model: dependency-free L1/IRLS median regression over the scheduled feature
  contract plus the train's historical median delay.
- Result: holdout MAE 2.559 minutes versus 2.617 for station/peak median and
  2.987 for zero delay on 1,638 labels. The 2.22% improvement is real but small.
- Serving: only for the matching observed holdout with an evaluated artefact.
  Responses are `mode: observed_historical` and explicitly retrospective. Real
  scheduled releases remain unavailable.

Raw data, derived releases, and the model artefact stay Git-ignored pending a
licensing decision. Details are in [`OBSERVED_MODEL.md`](OBSERVED_MODEL.md).
