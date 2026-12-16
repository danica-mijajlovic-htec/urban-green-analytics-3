# API

The API is how people and other systems work with Urban Green's operational data. It is built with FastAPI, talks to Postgres through SQLAlchemy and is tested with pytest.

## Structure

```
api/
├── main.py              # creates the app, checks settings at startup, includes the routers
├── config.py            # settings from environment variables starting with API_
├── db.py                # SQLAlchemy engine and one session per request
├── routers/             # HTTP: paths, status codes, request and response handling
├── services/            # logic, independent of HTTP and of SQLAlchemy
├── data_access/         # the only code that runs SQL queries
├── schemas/             # Pydantic models for request and response bodies
├── tests/               # unit tests, no database needed
│   ├── conftest.py      # shared fixtures: test client, clean state after each test
│   ├── test_config.py   # settings and the startup check
│   └── test_health.py   # /health with the database reachable and unreachable
├── Dockerfile
└── bruno/               # Bruno collection for calling the API by hand
```

A request goes router → service → data access. Routers deal with HTTP, services hold the logic, and data access is a thin layer that only talks to the database. Services depend on a protocol rather than on the data-access classes, so a test can hand them a fake.

The code is the `api` package, so modules are imported as `from api.config import …` from the repository root, with no extra path settings.

The schema belongs to the init scripts in `services/postgres/`. The API never creates or alters tables.

## Settings

All settings come from environment variables that start with `API_`. They are documented in `.env.example`.

| Variable | Meaning |
|---|---|
| `API_DATABASE_URL` | SQLAlchemy URL of the operational database, e.g. `postgresql+psycopg://user:password@postgres-operational-db:5432/urban_green` |
| `API_PORT` | Port on which Docker Compose exposes the API on the host. The default is 8000. |

Settings are checked when the app starts. Without `API_DATABASE_URL` the API stops right away with a validation error naming the missing setting.

## Run

### With Docker Compose

From the repository root:

```bash
docker compose up -d --build
docker compose ps
```

The API starts only once `postgres-operational-db` is healthy. It has its own health check, so `docker compose ps` shows `fastapi-operational-api` as `healthy` once `/health` answers.

- Health: http://localhost:8000/health
- Interactive docs: http://localhost:8000/docs

Logs:

```bash
docker compose logs fastapi-operational-api
```

### Locally, outside Docker

Postgres has to be running. Run it from the repository root. If the API container is running too, stop it first (`docker compose stop fastapi-operational-api`) or add `--port 8001`, because both use port 8000. Outside Docker the database is reached through `localhost` and `POSTGRES_PORT`, not through the service name:

```bash
API_DATABASE_URL="postgresql+psycopg://<user>:<password>@localhost:<POSTGRES_PORT>/<database>" uv run fastapi dev api/main.py
```

## Health endpoint

`GET /health` runs `SELECT 1` against the database.

| Database | Status | Body |
|---|---|---|
| reachable | `200` | `{"status": "ok", "database": "reachable"}` |
| unreachable | `503` | `{"status": "unavailable", "database": "unreachable"}` |

A connection attempt gives up after 3 seconds, so `/health` answers `503` quickly even when the database host doesn't respond. When the check fails, the reason (wrong password, wrong host, database down) is logged.

## Resources

| Resource | Endpoints |
|---|---|
| Farms | `GET/POST /farms`, `GET/PATCH/DELETE /farms/{id}` |
| Sensors | `GET/POST /sensors`, `GET/PATCH/DELETE /sensors/{id}` |
| Crops | `GET/POST /crops`, `GET/PATCH/DELETE /crops/{id}` |
| Harvests | `GET/POST /harvests`, `GET/PATCH/DELETE /harvests/{id}` |
| Reference values (read-only) | `GET /sensor-types`, `/crop-categories`, `/infrastructure-types`, `/growing-system-types`, `/quality-grades`, `/cities` |

Interactive docs: http://localhost:8000/docs

### Conventions

- **Lists** return `{"items", "total", "limit", "offset"}`. `limit` defaults to 50 (maximum 100). Filters: farms by `city_id`, `infrastructure_type_id`, `growing_system_type_id`, `name`; sensors by `farm_id`, `sensor_type_id`; crops by `category_id`, `name`; harvests by `farm_id`, `crop_id`, `quality_grade_id`, `harvested_from`, `harvested_to`.
- **Errors** always look like `{"error": {"code", "message", "details"}}`: 404 missing, 409 duplicate name or serial number, 422 invalid input or unknown reference.
- **Updates** are `PATCH` and change only the fields sent. A sensor's farm cannot be changed.
- **Deleting** marks `is_deleted` and keeps the row. Deleted rows are hidden from every ORM query by default (`data_access/soft_delete.py`). Deleting a farm also deletes its sensors. The names and serial numbers of deleted rows stay reserved.
- **Timestamps** (`created_at`, `updated_at`) are UTC epoch seconds, set by the API.
- **A harvest has two times.** `harvested_at` is when the crop was harvested: the client sends it, it can't be in the future, and a later change can't move it past `created_at`. `created_at` is when the harvest was logged, set by the API. About one harvest in ten is logged days after it happened, so reports by harvest date must group by `harvested_at`.
- **A harvest's farm and crop never change.** `PATCH /harvests/{id}` accepts only `quality_grade_id`, `weight_kg` and `harvested_at`. Deleting a farm, crop or quality grade keeps its harvests, as history: they still load, with `"is_deleted": true` on the deleted farm, crop or grade.
- **The harvest list sorts** by `harvested_at` or `weight_kg`, ascending, or descending with a leading `-`, newest harvest first by default. `harvested_from` and `harvested_to` include their bounds.

## Performance

The harvest table holds about 50,000 rows and grows every day. Its list is backed by three partial indexes in `services/postgres/db/init/08_create_harvest_indexes.sql`: by harvest time, by farm then harvest time, and by weight. Each holds only rows that are not deleted, with the same `is_deleted IS false` condition that `data_access/soft_delete.py` adds to every query. Postgres does not use a partial index on `is_deleted = false` for an `IS false` query.

`04_create_indexes.sql` already indexes `harvests` by `farm_id` and by `updated_at`. Neither helps the default list or the sort by weight: without the new indexes, Postgres reads the whole table and sorts it to return one page, about 10 ms in the database. The farm index finds a farm's harvests quickly, but they still have to be sorted. With the new indexes, each of these reads only the rows of the page, in under 0.1 ms. Counting the matching rows for `total` uses the same indexes when the list is filtered. Counting every harvest reads the whole table whichever way it goes, about 5 ms today.

Measured through the API over the seeded database, every harvest list call answers in about 10 ms or less, except the deepest page (`offset=40000`) at about 30 ms. Offset paging gets slower the deeper a client pages, since Postgres still steps over every skipped row. At today's size that cost is small, so the list keeps offset paging, like every other list. Keyset paging is the next step if the deepest page passes about 200 ms.

## Bruno

`api/bruno/` holds a Bruno collection. Open it in Bruno, choose the `local` environment and run a folder. Update the matching `.bru` file whenever an endpoint changes.

## Tests

From the repository root:

```bash
uv run pytest
```

The tests never need a running database. In a test, FastAPI's `dependency_overrides` replace the data-access layer with a fake, so routers and services are tested on their own. The `client` fixture in `tests/conftest.py` clears every override and the cached settings after each test, so no test depends on state another one left behind. `test_harvest_repository.py` runs the real harvest repository against an in-memory SQLite database, to check the filters, the sort order and that a harvest of a deleted farm still loads.

## Coverage

`uv run pytest` measures coverage and fails below 90%. The threshold is set once in `pyproject.toml`, so local runs and CI apply the same rule. The report in the terminal lists the lines that no test runs.

`api/data_access/` and `api/db.py` are left out of the coverage figure. They are the only code that talks to SQLAlchemy, and a unit test without a database can't show that a SQL query is right. Business logic is kept out of them, so leaving them out hides nothing that matters. Their queries are checked by hand against the seeded database. The tests in `api/tests/` are left out too, since they are part of the `api` package but are not application code.

## CI

Every pull request to `main` runs the `test` job in `.github/workflows/lint.yaml`. It fails when a test fails or coverage drops below 90%.