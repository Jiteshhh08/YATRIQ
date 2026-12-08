# Prompt 05 — Database and API Implementation

Read `AGENTS.md`, `docs/ARCHITECTURE.md`, and `docs/API_SPEC.md`.

Implement only the database and Express API contracts needed by the current milestone.

Requirements:
- Use PostgreSQL; add PostGIS only where spatial queries are actually needed.
- Create versioned migrations rather than relying on manual database edits.
- Use stable IDs and enforce foreign keys and useful indexes.
- Keep scheduled, observed, predicted, and synthetic records distinct.
- Validate requests and return consistent error responses.
- Do not expose database credentials or internal ML service details.
- Do not add endpoints that return fabricated train status or predictions.
- Add integration tests for implemented endpoints.

First inspect the current code and identify the minimum required schema. Do not implement speculative fields for unavailable railway operations such as signalling occupancy or platform allocation.
