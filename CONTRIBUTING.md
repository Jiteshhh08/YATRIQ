# Contributing to YATRIQ

## Development principles

-   Use JavaScript for the React frontend and Node.js backend.
-   Use Python for data processing, model training, and FastAPI
    inference.
-   Keep API contracts and data schemas documented.
-   Keep raw datasets separate from processed outputs.
-   Never commit secrets, credentials, or restricted datasets.
-   Do not label synthetic data as real operational data.
-   Do not claim live train tracking without a verified live feed.

## Branching

Use short-lived feature branches: - `feat/...` for features - `fix/...`
for bug fixes - `docs/...` for documentation - `data/...` for data
pipeline changes - `ml/...` for model work

## Pull request checklist

-   [ ] Scope is clear and limited.
-   [ ] Tests or validation steps are included.
-   [ ] Dataset source/licence is documented if data changes.
-   [ ] No secrets or restricted data are committed.
-   [ ] API/schema changes are documented.
-   [ ] Predictions are not presented as observed/live values.
-   [ ] Model changes include evaluation against the same baseline and
    holdout.

## Code quality

-   Validate external input.
-   Handle missing data explicitly.
-   Use meaningful names and small modules.
-   Avoid hard-coded machine-specific paths.
-   Record random seeds for reproducible ML experiments.
-   Keep training scripts separate from inference endpoints.
