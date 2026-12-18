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
├──seed.py   # python -m api.seed: loads the users, see Seeding users
├── dependencies.py      # login scheme and the token check, shared by routers
└── bruno/               # Bruno collection for calling the API by hand
```

A request goes router → service → data access. Routers deal with HTTP, services hold the logic, and data access is a thin layer that only talks to the database. Services depend on a protocol rather than on the data-access classes, so a test can hand them a fake.

The code is the `api` package, so modules are imported as `from api.config import …` from the repository root, with no extra path settings.

The schema belongs to the init scripts in `services/postgres/`. The API never creates or alters tables.

## Settings

All settings come from environment variables that start with `API_`. They are documented in `.env.example`.
Each part reads only what it needs. The API needs `API_DATABASE_URL`,
`API_JWT_SECRET` and `API_JWT_EXPIRE_MINUTES`. The seed step needs
`API_DATABASE_URL`, `API_SEED_USERS` and `API_USERS_CSV_PATH`, and no
token settings, so its container never holds the signing secret.

| Variable | Meaning |
|---|---|
| `API_DATABASE_URL` | SQLAlchemy URL of the operational database, e.g. `postgresql+psycopg://user:password@postgres-operational-db:5432/urban_green` |
| `API_PORT` | Port on which Docker Compose exposes the API on the host. The default is 8000. |

Settings are checked when the app starts. Without `API_DATABASE_URL` the API stops right away with a validation error naming the missing setting.

| `API_JWT_SECRET` | Secret that signs login tokens. Required, at least 32 characters. Generate one with `openssl rand -hex 32`. |
| `API_JWT_EXPIRE_MINUTES` | Token lifetime in minutes, from 1 to 1440. Required. |
| `API_SEED_USERS` | `true` loads the users from the CSV at startup. Default `false`. Development only. |
| `API_USERS_CSV_PATH` | CSV the seed reads. Default `/data/users_export.csv`. |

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
| Reference values (read-only) | `GET /sensor-types`, `/crop-categories`, `/infrastructure-types`, `/growing-system-types`, `/cities`, `/quality-grades` |
| Auth | `POST /v1/auth/login` (the only endpoint besides `/health` that needs no token) |

Interactive docs: http://localhost:8000/docs

### Conventions

- **Lists** return `{"items", "total", "limit", "offset"}`. `limit` defaults to 50 (maximum 100). Filters: farms by `city_id`, `infrastructure_type_id`, `growing_system_type_id`, `name`; sensors by `farm_id`, `sensor_type_id`; crops by `category_id`, `name`. Harvests are filtered by `farm_id`, `crop_id`, `quality_grade_id` and a time range (`harvested_from`, `harvested_to`, both inclusive) and sorted with `sort` (see Harvests below).
- **Errors** always look like `{"error": {"code", "message", "details"}}`: 404 missing, 409 duplicate name or serial number, 422 invalid input or unknown reference.
- **Updates** are `PATCH` and change only the fields sent. A sensor's farm cannot be changed.
- **Deleting** marks `is_deleted` and keeps the row. Deleted rows are hidden from every ORM query by default (`data_access/soft_delete.py`). Deleting a farm also deletes its sensors. The names and serial numbers of deleted rows stay reserved.
- **Timestamps** are UTC epoch seconds everywhere. `created_at` and `updated_at` are set by the API. The only time a client sends is a harvest's `harvested_at`.
- **Authentication.** Every endpoint except `/health` and `/v1/auth/login` needs `Authorization: Bearer <token>`. A missing, malformed, tampered or expired token gets `401` with `WWW-Authenticate: Bearer`.

### Harvests

A harvest has two times:

- `harvested_at` is when the crop was harvested. The client sends it, and it can't be later than the moment the harvest is recorded, so a time in the future is rejected with 422.
- `created_at` is when the harvest was recorded in the API. The API sets it.

Harvests stay as history when their farm, crop or quality grade is deleted. They are still listed and returned, and the response marks that farm, crop or grade with `"deleted": true`. A new harvest or an update must point to a farm, crop and grade that are not deleted.

`sort` takes `harvested_at`, `weight_kg` or `created_at`, with a leading `-` for descending. The default is `-harvested_at`, newest first. Harvests with the same value are ordered by `id` in the same direction, so pages never overlap.

The list is backed by two partial indexes in `services/postgres/db/init/04_create_indexes.sql`, `(harvested_at DESC, id DESC)` and `(weight_kg DESC, id DESC)`, both `WHERE is_deleted IS false`. They match the order and the deleted-row condition that the API sends, so the first page is read straight from the index instead of sorting the whole table. With about 50,000 harvests every list request answers in under 50 ms. The condition is written as `IS false` because that is what SQLAlchemy sends, and Postgres uses a partial index only when the query's condition matches it.

## Authentication

`POST /v1/auth/login` takes a form with `username` (the email) and
`password`, and returns `{"access_token", "token_type", "expires_in"}`.
Send the token as `Authorization: Bearer <token>`. In the interactive
docs, click **Authorize** and enter the email and password.

The token is a JWT signed with HS256, and it holds only the user id,
when it was issued and when it expires. The API checks the signature
and the expiry and never looks a session up, so it stays stateless.
A token can't be taken back once it is issued, so its lifetime is
short and comes from `API_JWT_EXPIRE_MINUTES`. A user who is deleted
keeps a token that was already issued until it expires, but cannot
log in again.

A wrong email and a wrong password get the same `401`, and an unknown
email costs as much time as a wrong password, so neither the answer
nor its speed says which accounts exist.

Passwords are hashed with Argon2id (`argon2-cffi`) and tokens are
made with PyJWT. The secret comes from `API_JWT_SECRET` and is never
logged. Every route under `/v1` is protected by one dependency on the
`/v1` router in `main.py`, so a new route is locked by default.
`tests/test_auth.py` walks every registered route to prove it.

Not included: limiting login attempts, and refresh tokens.

## Seeding users

`python -m api.seed` loads `data/users_export.csv` into `users` and
`user_permissions`. Passwords are hashed with Argon2id on the way in;
the plain-text column is never stored or logged.

In Docker Compose it runs as the one-shot service `fastapi-seed-users`,
and the API starts only after it has finished successfully. Only that
service mounts `data/`, so the API container never sees the plain-text
passwords. It does nothing unless `API_SEED_USERS=true`, which is meant
for development machines: every seeded user shares one known password.
It also gets no token settings, because it never signs a token.

It is safe to run again. A user whose email already exists (deleted
ones included) is skipped together with their permissions, so changes
made later are never undone. All new users are created in one
transaction, and a lock stops two runs from racing. Seed data that
can't be resolved, such as an unknown farm, stops it with a message
that names the CSV line.

## Bruno

`api/bruno/` holds a Bruno collection. Open it in Bruno, choose the `local` environment and run a folder. Update the matching `.bru` file whenever an endpoint changes.

## Tests

From the repository root:

```bash
uv run pytest
```

The tests never need a running database. In a test, FastAPI's `dependency_overrides` replace the data-access layer with a fake, so routers and services are tested on their own. The `client` fixture in `tests/conftest.py` clears every override and the cached settings after each test, so no test depends on state another one left behind.

## Coverage

`uv run pytest` measures coverage and fails below 90%. The threshold is set once in `pyproject.toml`, so local runs and CI apply the same rule. The report in the terminal lists the lines that no test runs.

`api/data_access/` and `api/db.py` are left out of the coverage figure. They are the only code that talks to SQLAlchemy, and a unit test without a database can't show that a SQL query is right. Business logic is kept out of them, so leaving them out hides nothing that matters. Their queries are checked by hand against the seeded database. The harvest queries are also tested in `tests/test_harvest_repository.py`, which runs the real repository on an in-memory SQLite database. The tests in `api/tests/` are left out too, since they are part of the `api` package but are not application code.

## CI

Every pull request to `main` runs the `test` job in `.github/workflows/lint.yaml`. It fails when a test fails or coverage drops below 90%.