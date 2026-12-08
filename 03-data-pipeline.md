# Prompt 03 — Build the Data Pipeline

Proceed only after the dataset has passed the audit in `prompts/02-dataset-audit.md` and the team has approved its use.

Read `AGENTS.md` and `docs/DATASET_STRATEGY.md`.

Implement a reproducible data pipeline for the approved dataset:
1. Preserve source files separately from processed files, subject to licence.
2. Validate required columns and types.
3. Standardise station/service identifiers and timestamps.
4. Handle timezone and midnight crossings.
5. Detect duplicates, missing values, impossible station sequences, and implausible time values.
6. Derive delay labels only where actual observations and matching scheduled events both exist.
7. Produce a machine-readable quality report and a human-readable summary.
8. Record source version, transformations, and limitations.

Do not silently drop large groups of rows. Report exclusions and their reasons. Add tests for parsing and validation. Do not build prediction models in this task.
