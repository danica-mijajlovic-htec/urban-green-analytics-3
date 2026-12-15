# API

The API is how people and other systems work with Urban Green's operational data. It is built with FastAPI, talks to Postgres through SQLAlchemy and is tested with pytest.

## Structure

```
api/
├── main.py              # creates the app, checks settings at startup, includes the routers
├── config.py            # settings from environment variables starting with API_
├── db.py                # SQLAlchemy engine and one session per request
├── errors.py            # the one error format and its handlers
├── models/              # SQLAlchemy models of the existing tables
├── routers/             # HTTP: paths, status codes, request and response handling
├── services/            # logic, independent of HTTP and of SQLAlchemy
├── data_access/         # the only code that runs SQL queries
├── schemas/             # Pydantic models for request and response bodies
├── tests/               # unit tests, no database needed
│   ├── conftest.py      # shared fixtures: test client, clean state after each test
│   └── test_*.py        # one file per router, plus config, errors, models and repositories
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

## Endpoints

| Resource | Endpoints |
|---|---|
| Farms, sensors, crops | `GET` and `POST /<resource>`, and `GET`, `PATCH` and `DELETE /<resource>/{id}` |
| Reference values | `GET /cities`, `/infrastructure-types`, `/growing-system-types`, `/sensor-types`, `/crop-categories` |
| Health | `GET /health` |

Quality grades and roles are not exposed yet, because only harvests and users need them.

- **Lists** are paginated with `limit` (default 25, maximum 100) and `offset`, and return `{"items": [...], "total": ..., "limit": ..., "offset": ...}`. Filters: farms by `city_id`, sensors by `farm_id` and `sensor_type_id`, crops by `crop_category_id`.
- **Updates** use `PATCH`: only the fields that are sent change. A sensor's farm can't be changed, so sending `farm_id` is a 422.
- **Errors** always have the same shape, for example `{"code": "not_found", "message": "Farm 7 not found", "details": null}`. 404 is a missing row, 409 a duplicate name or serial number(also when two requests collide at the same moment), and 422 invalid input or a reference that doesn't exist.

## Health endpoint

`GET /health` runs `SELECT 1` against the database.

| Database | Status | Body |
|---|---|---|
| reachable | `200` | `{"status": "ok", "database": "reachable"}` |
| unreachable | `503` | `{"status": "unavailable", "database": "unreachable"}` |

A connection attempt gives up after 3 seconds, so `/health` answers `503` quickly even when the database host doesn't respond. When the check fails, the reason (wrong password, wrong host, database down) is logged.

## Deleting

A delete only sets `is_deleted` and keeps the row. A deleted row disappears from lists and returns 404. One hook in `models/base.py` adds the `is_deleted` filter to every query, so no query has to remember it.

- Deleting a **farm** also marks its sensors as deleted, in one transaction, because a sensor can't exist without its farm. Its harvests are kept, they are history.
- Deleting a **crop** or a **sensor** changes only that row.
- Names and serial numbers stay reserved after a delete, so creating a row with a deleted row's name returns 409. This follows the data model.

## `updated_at`

The service sets `updated_at` on every update and delete and `created_at` never changes. It is set in the API and not by a database trigger, because the logic can be unit-tested and the schema scripts stay unchanged. A change made directly in SQL does not update it.

## Tests

From the repository root:

```bash
uv run pytest
```

The tests never need a running database. In a test, FastAPI's `dependency_overrides` replace the data-access layer with a fake, so routers and services are tested on their own. The `client` fixture in `tests/conftest.py` clears every override and the cached settings after each test, so no test depends on state another one left behind.

## Coverage

`uv run pytest` measures coverage and fails below 90%. The threshold is set once in `pyproject.toml`, so local runs and CI apply the same rule. The report in the terminal lists the lines that no test runs.

`api/data_access/` and `api/db.py` are left out of the coverage figure. They are the only code that talks to SQLAlchemy, and a unit test without a database can't show that a SQL query is right. Business logic is kept out of them, so leaving them out hides nothing that matters. Their queries are checked by hand against the seeded database. The tests in `api/tests/` are left out too, since they are part of the `api` package but are not application code.

## Bruno collection

`api/bruno/` has one request for every endpoint and a `Local` environment. Open the folder in Bruno, select `Local` and run the collection. The folders are numbered because the requests depend on each other: the id of a created farm is reused by the sensor requests. Every run creates rows with unique names and marks them deleted at the end.

## CI

Every pull request to `main` runs the `test` job in `.github/workflows/lint.yaml`. It fails when a test fails or coverage drops below 90%.