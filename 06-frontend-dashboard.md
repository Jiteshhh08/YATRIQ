# Prompt 06 — Initial React Dashboard

Read `AGENTS.md`, `docs/PROJECT_SCOPE.md`, and `docs/API_SPEC.md`.

Build a minimal React + JavaScript interface for the functionality that is actually implemented by the API.

Initial UI priorities:
- Corridor/station selection based on available database records.
- Historical analytics when verified observed data exists.
- Clear distinction between scheduled, observed, predicted, and synthetic data.
- Show source/data period and sample count where relevant.
- Show an explicit empty/unavailable state when data or predictions are absent.
- Responsive layout and accessible controls.

Do not create fake live maps, fake train positions, fake delay predictions, or notifications that imply a real operational feed. Do not hard-code station lists if they are supposed to come from the API. Add basic component tests or explain the testing gap.
