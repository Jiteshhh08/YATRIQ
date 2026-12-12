# Database

PostgreSQL 16. PostGIS is deliberately not enabled yet: no spatial query is
implemented, so adding it would be unused scope. Add it in a new migration when
station geography is actually queried.

## Layout

- `migrations/`: ordered, immutable SQL files applied by `backend/scripts/migrate.js`.
  `schema_migrations` records the filename and SHA-256 checksum; editing an
  applied migration is rejected.
- `seeds/`: reserved for non-sensitive reference data. The timetable release is
  loaded from `data/processed/timetable_release.json` by `backend/scripts/seed.js`,
  not from a hand-written SQL seed.

## Local workflow

```sh
npm run db:up        # start PostgreSQL (Docker Compose)
npm run db:migrate   # apply pending migrations
npm run db:seed      # load the processed timetable release
```

Then start the API against PostgreSQL:

```powershell
$env:DATA_SOURCE = 'postgres'
npm run dev:backend
```

The default `DATA_SOURCE=file` mode reads the JSON release directly and needs no
database. Both backends must expose the same API contract; the integration
tests in `backend/test/postgres.test.js` skip unless `TEST_DATABASE_URL` is set.

```powershell
$env:TEST_DATABASE_URL = 'postgres://yatriq:yatriq_local_dev@127.0.0.1:5432/yatriq'
npm test
```

## Separation rules

- `scheduled_events` accepts only `scheduled` and `synthetic_scheduled`.
- `observed_events` accepts only `observed` and has no seed data.
- `model_versions.data_type` is constrained to `observed`, so a synthetic model
  cannot be registered.
- A data release is either `scheduled` or `synthetic_scheduled`; observed data
  is stored separately rather than merged into the timetable. A third-party
  observed holdout used for retrospective evaluation is loaded in file mode
  only and is not seeded into the database.
- `predictions` references a registered model version, so no prediction can be
  stored without one.

## Reset

```sh
npm run db:down
docker volume rm yatriq_yatriq-db-data
npm run db:up
npm run db:migrate
npm run db:seed
```

The seed makes the release idempotent by deleting and re-inserting that
release inside one transaction. Do not point the seed script at a database that
already contains predictions referencing the same services.
