# API

The API is how people and other systems work with Urban Green's operational data. It is built with FastAPI, talks to Postgres through SQLAlchemy and is tested with pytest.

## Structure

```
api/
├── main.py              # creates the app, checks settings at startup, includes the routers
├── config.py            # settings from environment variables starting with API_
├── db.py                # SQLAlchemy engine, one session per request, hides soft-deleted rows
├── errors.py            # API errors and the handlers that return them as Problem Details
├── routers/             # HTTP: paths, status codes, request and response handling
├── services/            # logic, independent of HTTP and of SQLAlchemy
├── data_access/         # the only code that runs SQL queries, plus the SQLAlchemy models
├── schemas/             # Pydantic models for request and response bodies
├── tests/               # tests, no running database needed
│   ├── conftest.py      # shared fixtures: test client, clean state after each test
│   ├── test_*.py        # one file per resource, with a fake data-access layer
│   └── test_farm_repository.py  # the real farm repository against in-memory SQLite
├── Dockerfile
└── bruno/               # Bruno collection for calling the API by hand
```

A request goes router → service → data access. Routers deal with HTTP, services hold the logic, and data access is a thin layer that only talks to the database. Services depend on a protocol rather than on the data-access classes, so a test can hand them a fake.

The code is the `api` package, so modules are imported as `from api.config import …` from the repository root, with no extra path settings.

The schema belongs to the init scripts in `services/postgres/`. The API never creates or alters tables. The SQLAlchemy models in `data_access/models.py` only describe those tables.

## Endpoints

| Resource | Endpoints | Filters |
|---|---|---|
| Farms | `GET /v1/farms`, `GET /v1/farms/{id}`, `POST /v1/farms`, `PATCH /v1/farms/{id}`, `DELETE /v1/farms/{id}` | `city_id` |
| Sensors | `GET /v1/sensors`, `GET /v1/sensors/{id}`, `POST /v1/sensors`, `PATCH /v1/sensors/{id}`, `DELETE /v1/sensors/{id}` | `farm_id`, `sensor_type` |
| Crops | `GET /v1/crops`, `GET /v1/crops/{id}`, `POST /v1/crops`, `PATCH /v1/crops/{id}`, `DELETE /v1/crops/{id}` | `category` |
| Reference values | `GET /v1/sensor-types`, `GET /v1/crop-categories`, `GET /v1/infrastructure-types`, `GET /v1/growing-system-types`, `GET /v1/cities` | |
| Health | `GET /health` | |

Every endpoint, with its request and response bodies and examples, is described at http://localhost:8000/docs.

## Conventions

**Every resource is under `/v1`**, so a change that breaks clients can go under `/v2` while `/v1` keeps working. `/health` is not versioned.

These hold for every endpoint, so a client can rely on them.

**Lists are paginated.** `limit` (1 to 100, default 20) and `offset` (default 0) choose the page. Every list returns `{"items": [...], "total": 57, "limit": 20, "offset": 0}`, where `total` counts all matching rows, not only this page.

**Updates use `PATCH`.** Only the fields in the body change. A field can be left out, but not set to `null`.

**References use names, cities use ids.** A farm's infrastructure and growing system type, a sensor's type and a crop's category are sent and returned by name, as listed by the reference endpoints. A farm's city is sent as `city_id` and returned as an object with its name, region and country. A name or id that does not exist is a `422`, in a body and in a filter alike.

**A sensor stays on its farm.** `PATCH /v1/sensors/{id}` does not accept `farm_id`.

**Timestamps** (`created_at`, `updated_at`) are UTC epoch seconds. A database trigger keeps `updated_at` current on every update, whoever makes it, and keeps `created_at` from changing.

**Errors** always have the same shape ([RFC 9457](https://www.rfc-editor.org/rfc/rfc9457) Problem Details, `Content-Type: application/problem+json`):

```json
{
  "type": "about:blank",
  "title": "Resource not found",
  "status": 404,
  "detail": "Farm 7 does not exist.",
  "instance": "/v1/farms/7"
}
```

| Status | When |
|---|---|
| `404` | The resource does not exist or was deleted. |
| `409` | A name or serial number is already taken. |
| `422` | A field is invalid (the body then lists them under `errors`), or a referenced name or id does not exist. |

**Deleting is a soft delete.** `DELETE` sets `is_deleted` and keeps the row. From then on the resource is left out of every list, and getting, changing or deleting it again is a `404`. Every query leaves deleted rows out by default, through a rule on the session in `db.py`. A query that needs them passes `execution_options(include_deleted=True)`.

Deleting a farm also deletes its sensors, in the same transaction, since a sensor can't move to another farm. Its harvests stay, as the farm's history.

A deleted row keeps its name or serial number, so a new farm, crop or sensor can't reuse it (`409`).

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

Set the variable for this one command, as above, rather than with `export`. An exported `API_DATABASE_URL` is also picked up by `docker compose up`, which then gives the API container a `localhost` URL it can't reach.

## Health endpoint

`GET /health` runs `SELECT 1` against the database.

| Database | Status | Body |
|---|---|---|
| reachable | `200` | `{"status": "ok", "database": "reachable"}` |
| unreachable | `503` | `{"status": "unavailable", "database": "unreachable"}` |

A connection attempt gives up after 3 seconds, so `/health` answers `503` quickly even when the database host doesn't respond. When the check fails, the reason (wrong password, wrong host, database down) is logged.

## Bruno

`api/bruno/` is a Bruno collection with a request for every endpoint, including the main error cases. Open it in Bruno with **Open Collection**, choose the `local` environment, and run the whole collection. Every request asserts its status and key fields, and the requests that create something save its id for the ones that follow, so the collection can be run again and again.

## Tests

From the repository root:

```bash
uv run pytest
```

The tests never need a running database. In most tests FastAPI's `dependency_overrides` replace the data-access layer with a fake, so routers and services are tested on their own, for every endpoint's success and failure paths. `test_farm_repository.py` runs the real farm repository against an in-memory SQLite database, to show that deleting a farm deletes its sensors and that deleted rows stay hidden. The `client` fixture in `tests/conftest.py` clears every override and the cached settings after each test, so no test depends on state another one left behind.

## Coverage

`uv run pytest` measures coverage and fails below 90%. The threshold is set once in `pyproject.toml`, so local runs and CI apply the same rule. The report in the terminal lists the lines that no test runs.

`api/data_access/` and `api/db.py` are left out of the coverage figure. They are the only code that talks to SQLAlchemy, and a unit test with a fake can't show that a SQL query is right. Business logic is kept out of them, so leaving them out hides nothing that matters. The farm repository's delete is tested against SQLite, and the queries are checked by hand against the seeded database. The tests in `api/tests/` are left out too, since they are part of the `api` package but are not application code.

## CI

Every pull request to `main` runs the `test` job in `.github/workflows/lint.yaml`. It fails when a test fails or coverage drops below 90%.