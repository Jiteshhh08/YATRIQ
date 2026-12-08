# Prompt 02 — Dataset Feasibility Audit

Read `AGENTS.md`, `docs/DATASET_STRATEGY.md`, `docs/PROJECT_SCOPE.md`, and `docs/ML_APPROACH.md`.

Objective: determine whether the candidate data can support delay prediction for Mumbai suburban railways.

For each dataset actually inspected, report:
- Source, publisher, URL, access date, and licence/terms.
- Whether it includes Mumbai suburban services and which corridor(s).
- Date range and record count.
- Whether times are scheduled or actual observed values.
- Whether train/service, station, direction, service date, and timetable version can be matched.
- Missingness, duplicates, suspicious values, and coverage gaps.
- Whether it is suitable for descriptive analysis, supervised delay prediction, simulation only, or not suitable.

Rules:
- Do not treat a timetable as actual-running data.
- Do not infer Mumbai suburban coverage from a general Indian Railways dataset title.
- Do not bypass access controls or terms.
- Do not fabricate a favourable result. Mark unverified items as unverified.
- Do not build a model yet.

Finish with a go/no-go recommendation for supervised delay prediction and identify the single best-supported corridor, if any.
