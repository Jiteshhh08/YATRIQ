# Prompt 04 — First Delay Model and Baseline Comparison

Proceed only if valid actual-running labels are available and documented.

Read `AGENTS.md`, `docs/ML_APPROACH.md`, and the approved dataset audit.

Implement a reproducible first ML experiment:
1. Define the prediction target and prediction cut-off point precisely.
2. Exclude any feature unavailable at that cut-off point.
3. Create chronological or train-run-grouped train/validation/test splits.
4. Establish simple baselines (scheduled/zero-delay and historical median or mean where valid).
5. Train one simple regression model before trying complex models.
6. Compare all methods on the same untouched holdout data.
7. Report MAE, RMSE, median absolute error, bias, sample count, and coverage.
8. Break down errors by station, direction, and time bucket when sample sizes permit.
9. Save the model, feature schema, data version, code version, and metrics.

Do not use synthetic labels as real-world targets. Do not claim the model is useful unless it beats a reasonable baseline on held-out data. If the dataset does not support the task, stop and report why.
