# YATRIQ --- Container and deployment notes

**Status:** local/container runbook for a non-safety-critical research
prototype. It is not a production deployment guide and it is not evidence of a
public deployment.

The committed default is the labelled **synthetic scheduled** release. Real
scheduled prediction stays unavailable, and no live data feed is deployed. See
[`SECURITY_REVIEW.md`](SECURITY_REVIEW.md) before exposing anything beyond a
local machine.

## 1. What the Compose stack runs

| Service | Image / build | Port | Purpose |
| --- | --- | --- | --- |
| `frontend` | `frontend/Dockerfile` (Node build + nginx) | `8080:80` | Static dashboard, proxies `/api/` to `backend` |
| `backend` | `backend/Dockerfile` (Node 20) | `3001:3001` | Express API over the file release by default |
| `ml` | `ml-service/Dockerfile` (Python 3.12) | `8000:8000` | FastAPI simulation/observed contract |
| `db` | `postgres:16-alpine` | `5432:5432` | Optional PostgreSQL path; not used by default |

All services have Docker health checks. `backend` waits for `ml`, and
`frontend` waits for `backend`.

## 2. Run

```sh
docker compose up --build
```

Open `http://localhost:8080`. The API is at `http://localhost:3001/health` and
the ML service at `http://localhost:8000/health`.

Stop and remove containers:

```sh
docker compose down
```

Remove the database volume as well (destructive, local only):

```sh
docker compose down -v
```

## 3. Configuration

The Compose file passes the minimum environment needed for the committed demo:

| Variable | Value |
| --- | --- |
| `DATA_RELEASE_PATH` | `/app/data/processed/timetable_release.json` |
| `SCENARIO_REPORT_PATH` | `/app/data/processed/scenario_report.json` |
| `ML_SERVICE_URL` | `http://ml:8000` |
| `YATRIQ_DATA_RELEASE` | `/app/data/processed/timetable_release.json` |

To use another release, rebuild the images with that file at
`data/processed/timetable_release.json` or add a read-only bind mount and point
the environment variables at it. Do not bake a restricted dataset into an image
that will be shared.

### Optional PostgreSQL path

The default stack serves the file release. To exercise the database path:

```sh
docker compose up -d db
npm run db:migrate
npm run db:seed
```

Then run the API with `DATA_SOURCE=postgres` and `DATABASE_URL` pointing at the
database. This is still a local research path; the schema keeps scheduled,
observed, model, and prediction records separate.

## 4. Health and failure behaviour

- `GET /health` on the API and ML service returns liveness.
- `GET /ready` on the ML service returns `503` when the active release has no
  usable model. That is the expected state for a real scheduled release.
- The API returns `503` for prediction rather than substituting scheduled
  times.
- The dashboard renders explicit unavailable states when the API or ML service
  is down.

## 5. Deliberate non-goals

This stack does not include and must not be treated as providing:

- live train positions, signalling, interlocking, or train-control integration;
- official or field-validated delay predictions;
- authentication, user accounts, or personal data;
- TLS termination, WAF, DDoS protection, or a secrets manager;
- horizontal scaling, shared rate-limit state, or production observability;
- a public licence for the repository or for restricted source PDFs;
- a safety-critical or passenger-facing service.

The in-memory rate limiter is per process. Running multiple API replicas would
weaken it. The nginx configuration is a local reverse proxy, not a hardened edge.

## 6. Before any public exposure

1. Complete [`SECURITY_REVIEW.md`](SECURITY_REVIEW.md) actions, including a
   repository licence decision.
2. Replace the local Postgres password and keep secrets out of images.
3. Add TLS and an authenticated reverse proxy if the prototype is shared.
4. Confirm every dataset's redistribution terms and keep restricted raw data
   out of the image.
5. Keep the simulation and third-party observed labels visible in the UI.
6. Obtain an authorised, field-validated observation dataset before enabling an
   official model. Deployment cannot substitute for that data gate.
