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
| Harvests | `GET /v1/harvests`, `GET /v1/harvests/{id}`, `POST /v1/harvests`, `PATCH /v1/harvests/{id}`, `DELETE /v1/harvests/{id}` | `farm_id`, `crop_id`, `quality_grade`, `harvested_from`, `harvested_to`; `sort` |
| Reference values | `GET /v1/sensor-types`, `GET /v1/crop-categories`, `GET /v1/infrastructure-types`, `GET /v1/growing-system-types`, `GET /v1/quality-grades`, `GET /v1/cities` | |
| Health | `GET /health` | |

Every endpoint, with its request and response bodies and examples, is described at http://localhost:8000/docs.

## Conventions

These hold for every endpoint, so a client can rely on them.

**Every resource is under `/v1`**, so a change that breaks clients can go under `/v2` while `/v1` keeps working. `/health` is not versioned.

**Lists are paginated.** `limit` (1 to 100, default 20) and `offset` (default 0) choose the page. Every list returns `{"items": [...], "total": 57, "limit": 20, "offset": 0}`, where `total` counts all matching rows, not only this page.

**Updates use `PATCH`.** Only the fields in the body change. A field can be left out, but not set to `null`. A field the client may not set, or an unknown query parameter, is a `422`.

**References to resources use ids, references to reference values use names.** A farm's city, a sensor's farm and a harvest's farm and crop are sent by id. A farm's infrastructure and growing system type, a sensor's type, a crop's category and a harvest's quality grade are sent and returned by name, as listed by the reference endpoints. A name or id that does not exist is a `422`, in a body and in a filter alike.

**A sensor stays on its farm.** `PATCH /v1/sensors/{id}` does not accept `farm_id`.

**Times are UTC epoch seconds** everywhere, in bodies, responses and filters. A database trigger keeps `updated_at` current on every update, whoever makes it, and keeps `created_at` from changing.

**A harvest has two times.** `harvested_at` is when the crop was harvested: the client sends it, it can't be in the future, and a later change can't move it past `created_at`. `created_at` is when the harvest was logged: the API sets it, and a client can neither send nor change it. About one harvest in ten is logged days after it happened, so reports by harvest date must group by `harvested_at`, not `created_at`.

**A harvest's farm and crop never change.** `PATCH /v1/harvests/{id}` accepts only `quality_grade`, `weight_kg` and `harvested_at`.

**The harvest list sorts** by `harvested_at` or `weight_kg`, ascending, or descending with a leading `-`, newest first by default. `harvested_from` and `harvested_to` include their bounds.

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
| `422` | A field is invalid (the body then lists them under `errors`), a referenced name or id does not exist, or a value breaks a rule about the row it changes. |

**Deleting is a soft delete.** `DELETE` sets `is_deleted` and keeps the row. From then on the resource is left out of every list, and getting, changing or deleting it again is a `404`. Every query leaves deleted rows out by default, through a rule on the session in `db.py`. A query that needs them passes `execution_options(include_deleted=True)`.

Deleting a farm also deletes its sensors, in the same transaction, since a sensor can't move to another farm. Its harvests stay, as the farm's history.

A deleted row keeps its name or serial number, so a new farm, crop or sensor can't reuse it (`409`).

## Performance

The harvest table holds about 50,000 rows and grows every day. Its list is backed by three partial indexes in `services/postgres/db/init/09_create_harvest_indexes.sql`: by harvest time, by farm then harvest time, and by weight. Each holds only rows that are not deleted, with the same `is_deleted IS false` condition that every query uses: Postgres does not use a partial index on `is_deleted = false` for an `IS false` query.

Measured through the API over the seeded database, every list call answers in under 10 ms, except the deepest page (`offset=40000`) at about 35 ms. Offset paging gets slower the deeper a client pages, since Postgres still steps over every skipped row. At today's size that cost is small, so the list keeps offset paging, like every other list. Keyset paging is the next step if the deepest page passes about 200 ms.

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

`api/bruno/` is a Bruno collection with a request for every endpoint, including the main error cases and a filtered harvest list. Open it in Bruno with **Open Collection**, choose the `local` environment, and run the whole collection. Every request asserts its status and key fields, and the requests that create something save its id for the ones that follow, so the collection can be run again and again.

## Tests

From the repository root:

```bash
uv run pytest
```

The tests never need a running database. In most tests FastAPI's `dependency_overrides` replace the data-access layer with a fake, so routers and services are tested on their own, for every endpoint's success and failure paths. For harvests they also check that every filter reaches the data-access layer and which fields a client may set on create and on update. `test_farm_repository.py` runs the real farm repository against an in-memory SQLite database, to show that deleting a farm deletes its sensors and that deleted rows stay hidden. `test_integrity.py` checks that only a broken unique constraint becomes a `409`. The `client` fixture in `tests/conftest.py` clears every override and the cached settings after each test, so no test depends on state another one left behind.

Unit tests can't measure speed: the timings above come from the seeded database, as described in the pull request that added the harvest list.

## Coverage

`uv run pytest` measures coverage and fails below 90%. The threshold is set once in `pyproject.toml`, so local runs and CI apply the same rule. The report in the terminal lists the lines that no test runs.

`api/data_access/` and `api/db.py` are left out of the coverage figure. They are the only code that talks to SQLAlchemy, and a unit test with a fake can't show that a SQL query is right. Business logic is kept out of them, so leaving them out hides nothing that matters. The farm repository's delete is tested against SQLite, and the queries are checked by hand against the seeded database. The tests in `api/tests/` are left out too, since they are part of the `api` package but are not application code.

## CI

Every pull request to `main` runs the `test` job in `.github/workflows/lint.yaml`. It fails when a test fails or coverage drops below 90%.