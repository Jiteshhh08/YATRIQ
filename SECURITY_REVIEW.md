# YATRIQ --- Privacy, licence, and security review

**Date:** 2026-12-14
**Scope:** repository, API, ML service, dashboard, container configuration, and
data handling.
**Method:** read-only inspection plus the test, build, and Compose checks listed
in the final report. No penetration test or external audit was performed.

## 1. Verdict

The prototype is suitable for **local research use only**. It is not cleared for
public deployment, passenger use, or operational railway use. The main blockers
are the missing repository licence decision, the absence of authentication and
TLS in the runbook, and restricted datasets that must never be redistributed.

## 2. Data inventory and privacy

| Data | Location | Committed? | Classification |
| --- | --- | --- | --- |
| Synthetic timetable fixture | `data/processed/timetable_release.json` | Yes | Generated, non-personal |
| Synthetic delay simulation | `data/simulation/` | Metadata only; observations ignored | Generated, non-personal |
| Synthetic what-if report | `data/processed/scenario_report.json` | Yes | Generated, non-personal |
| Real Western Railway PTT 78 PDFs and derived release | local `data/raw/`, `data/processed/wr_*` | No, Git-ignored | Publisher terms unclear |
| Third-party observed runs and releases | local `data/processed/observed_*` | No, Git-ignored | GPL-3.0 third-party data |

- No user accounts, cookies, analytics, telemetry, or personal data are
  collected by the application.
- The API does not accept or store passenger identities or contact details.
- Access logs are console output from the process and the reverse proxy; they
  are not shipped to a third party.
- The third-party observed dataset is stop-level train running data, not
  personal data, but it is still restricted by its own terms.

## 3. Secrets

- Secrets are read from environment variables (`DATABASE_URL`,
  `POSTGRES_PASSWORD`, service URLs).
- `.env` is Git-ignored, and `.env.example` contains only local placeholders.
- No credential, API key, or token is committed.
- A local `.env` file exists in the working tree; it is ignored and was not
  read or copied into any image.
- The Compose Postgres password is explicitly local-development only.

## 4. Application controls

| Control | State |
| --- | --- |
| Input validation | Route, service, station, direction, and date values are validated before use. |
| SQL | PostgreSQL queries use positional parameters (`$1`, `$2`); no free-form SQL is accepted. |
| Request size | JSON bodies are limited to 64 KB. |
| Error handling | One error shape; stack traces and credentials are not returned. |
| Security headers | `nosniff`, `DENY` framing, `no-referrer`, `no-store`. |
| CORS | Disabled by default; one explicit origin can be configured. |
| Rate limiting | In-memory, 120 requests/minute/client by default; per process only. |
| Authentication | **None.** The API is read-only except prediction, which is gated by release and model labels. |
| TLS | **None in the Compose stack.** A local nginx proxy serves HTTP. |
| Container user | Images run as their default user; no non-root hardening was added. |

## 5. Model and data-integrity controls

- Scheduled, observed, simulated, and predicted values stay in separate fields
  and tables.
- Real scheduled releases return `503` for prediction; the simulation model is
  accepted only for the matching synthetic release.
- Observed-historical responses are accepted only for the matching evaluated
  holdout and remain labelled retrospective, not live.
- The scenario endpoint refuses real, observed, or release-mismatched reports.
- Database constraints prevent synthetic or scheduled rows from being stored as
  observations.

These are product-integrity controls, not safety certification.

## 6. Supply chain

- npm dependencies are pinned and the lockfile is committed.
- Python runtime dependencies are pinned in `ml-service/requirements.txt`;
  `requirements.lock` records hashes.
- No CI pipeline, dependency-audit job, or image scanner is configured.
- Docker images use `node:20-alpine`, `python:3.12-slim`, `nginx:1.27-alpine`,
  and `postgres:16-alpine`. Tags are not digest-pinned.
- No third-party JavaScript is loaded from a CDN; the dashboard bundles its
  dependencies.

## 7. Licence findings

- The repository has **no root `LICENSE` file**. Copyright and reuse terms for
  YATRIQ's own code are therefore undecided. This must be resolved before any
  public release.
- The synthetic fixture and generated simulation/scenario reports are the
  project's own generated data.
- Western Railway PTT PDFs carry no explicit redistribution licence in this
  repository; they stay local and Git-ignored.
- The `yadavsaurabh/indian-railways-runs` dataset declares GPL-3.0. Raw data,
  derived releases, and observed model artefacts are Git-ignored and are not
  redistributed.
- No dataset is relicensed or presented as official railway data.

## 8. Required actions before public exposure

1. Add an explicit repository licence or keep the repository private.
2. Add authentication and TLS if the API is shared beyond localhost.
3. Run images as non-root and pin base images by digest.
4. Add CI for tests, dependency audit, and image scanning.
5. Decide retention and logging policy for any future observation collection.
6. Re-review every dataset's terms before publishing derived artefacts.
7. Keep the official-prediction gate closed until authorised, field-validated
   observations exist and a model is evaluated.

## 9. Residual risk

The largest residual risk is **misinterpretation**, not data breach: a viewer
could read synthetic or third-party retrospective output as real railway
performance. The UI and API carry explicit labels, and the documentation repeats
them, but no access control prevents a determined user from ignoring them.
