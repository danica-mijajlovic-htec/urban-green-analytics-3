# API

The API is how people and other systems work with Urban Green's operational data. It is built with FastAPI, talks to Postgres through SQLAlchemy and is tested with pytest.

## Structure

```
api/
├── main.py              # creates the app, checks settings at startup, includes the routers
├── config.py            # settings from environment variables starting with API_
├── db.py                # SQLAlchemy engine, one session per request, soft-delete filter
├── errors.py            # error types and the handlers that give every error one shape
├── pagination.py        # shared limit and offset query parameters
├── models/              # SQLAlchemy models, one per table
├── routers/             # HTTP: paths, status codes, request and response handling
├── services/            # logic, independent of HTTP and of SQLAlchemy
├── data_access/         # the only code that runs SQL queries
├── schemas/             # Pydantic models for request and response bodies
├── tests/               # unit tests, plus repository tests that need a database
├── Dockerfile
└── bruno/               # Bruno collection for calling the API by hand
```

A request goes router → service → data access. Routers deal with HTTP, services hold the logic, and data access is a thin layer that only talks to the database. Services depend on a protocol rather than on the data-access classes, so a test can hand them a fake.

Request and response bodies are Pydantic schemas in `schemas/`, separate from the SQLAlchemy models in `models/`. The API shape is designed for the client, not copied from the tables: a farm, for example, is returned with its location as one object and with names next to the ids of its city and types.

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

Resource endpoints are versioned under `/v1`. `/health` stays outside the version, so infrastructure checks don't change when the API does.

| Resource | Endpoints | Filters on the list |
|---|---|---|
| Farms | `GET POST /v1/farms`, `GET PATCH DELETE /v1/farms/{id}` | `name`, `city_id`, `infrastructure_type_id`, `growing_system_type_id` |
| Sensors | `GET POST /v1/sensors`, `GET PATCH DELETE /v1/sensors/{id}` | `farm_id`, `sensor_type_id`, `serial_number` |
| Crops | `GET POST /v1/crops`, `GET PATCH DELETE /v1/crops/{id}` | `name`, `crop_category_id` |
| Reference values | `GET /v1/cities`, `/v1/infrastructure-types`, `/v1/growing-system-types`, `/v1/sensor-types`, `/v1/crop-categories`, `/v1/quality-grades` | — |

Reference values are read-only. They are what a client needs to fill in a form, such as the cities and types for a new farm.

`/docs` lists every endpoint with its schemas, examples and possible errors.

## Conventions

These apply to every endpoint, including the ones added later.

### Status codes

| Situation | Status |
|---|---|
| Read or update succeeded | `200` |
| Created | `201`, with the new resource in the body |
| Deleted | `204`, no body |
| Invalid input, or a reference to something that doesn't exist | `422` |
| Resource doesn't exist or was deleted | `404` |
| A uniqueness rule is broken, e.g. a farm name that is taken | `409` |

Updates use `PATCH` and change only the fields that were sent. Unknown fields and `null` for a required field are rejected with `422`. A sensor's farm can't be changed after the sensor is created.

### Errors

Every error has the same shape, whatever caused it:

```json
{
  "error": {
    "code": "validation_error",
    "message": "The request contains invalid data",
    "details": [
      {"field": "location.latitude", "message": "Input should be less than or equal to 90"}
    ]
  }
}
```

`code` is stable and meant for programs: `validation_error`, `invalid_reference`, `not_found`, `conflict`, `method_not_allowed` or `internal_error`. `message` is for people. `details` names the fields at fault, when there are any.

Input is validated by the schemas before it reaches the database. If the database still rejects a write, the constraint that failed decides the answer: a unique constraint gives `409`, a foreign key `422 invalid_reference` and a check constraint `422 validation_error`. Unexpected errors return `500 internal_error` without internal details, and the full error is logged.

### Lists and pagination

Every list returns one page in the same shape:

```json
{"items": [], "total": 132, "limit": 25, "offset": 0}
```

`limit` defaults to 25 and can be at most 100. `offset` defaults to 0. `total` is the number of matching items on all pages. Related rows (a farm's city and types, a sensor's farm and type) are loaded in the same query as the page, so a page doesn't run one query per item.

### Times

The database stores times as epoch seconds. The API returns them as ISO 8601 strings in UTC, e.g. `2026-12-14T12:00:00Z`, and clients never send `created_at` or `updated_at`.

The API sets both: `created_at` once, when a row is created, and `updated_at` on every write, deletes included. This is done by SQLAlchemy column defaults on the shared columns of every model (`models/base.py`), so no service can forget it.

### Soft delete

Deleting a resource sets `is_deleted` and keeps the row. A deleted resource is left out of every list and `GET` returns `404` for it.

Leaving deleted rows out is the default, not something each query has to remember. An event in `db.py` adds `is_deleted = false` to every ORM select, for every table. A query that really needs deleted rows asks for them with `.execution_options(include_deleted=True)`. The only one that does is the uniqueness check, because the database keeps the names of deleted rows unique too.

What a delete does to the rows that refer to it:

| Deleted | Effect |
|---|---|
| Farm | The farm and all of its sensors are marked deleted, in one transaction. A sensor can never move to another farm, so it has no use once its farm is gone. Harvests are kept as historical records. |
| Crop | Only the crop is marked deleted. Harvests are kept. |
| Sensor | Only the sensor is marked deleted. |

A deleted farm can't receive new sensors, and the name of a deleted farm, crop or sensor serial number stays taken.

## Bruno

`api/bruno/` has a request for every endpoint. Open the folder in Bruno, pick the **Local** environment, and run single requests or the whole collection.

Each folder runs in order: create, list, get, update, delete, and then a get that expects `404`. The created item's id is saved for the next requests, and names include a timestamp, so the collection can run any number of times. The ids of the seed data it uses (city, types, farms) are variables in `environments/Local.bru`.

## Tests

From the repository root:

```bash
uv run pytest
```

Most tests don't need a database. In a test, FastAPI's `dependency_overrides` replace the data-access layer with a fake, so routers and services are tested on their own. The `client` fixture in `tests/conftest.py` clears every override and the cached settings after each test, so no test depends on state another one left behind.

The fakes can't show that the real queries are right, for example that they leave deleted rows out. `tests/test_repositories_db.py` runs the real repositories against the seeded database for that. These tests need `API_TEST_DATABASE_URL` and are skipped without it. Each test runs in a transaction that is rolled back, so the database doesn't change:

```bash
API_TEST_DATABASE_URL="postgresql+psycopg://<user>:<password>@localhost:<POSTGRES_PORT>/<database>" uv run pytest
```

## Coverage

`uv run pytest` measures coverage and fails below 90%. The threshold is set once in `pyproject.toml`, so local runs and CI apply the same rule. The report in the terminal lists the lines that no test runs.

`api/data_access/` and `api/db.py` are left out of the coverage figure. They are the only code that talks to SQLAlchemy, and a unit test without a database can't show that a SQL query is right. Business logic is kept out of them, so leaving them out hides nothing that matters. Their queries are checked by the repository tests against the seeded database. The tests in `api/tests/` are left out too, since they are part of the `api` package but are not application code.

## CI

Every pull request to `main` runs the `test` job in `.github/workflows/lint.yaml`. It fails when a test fails or coverage drops below 90%.