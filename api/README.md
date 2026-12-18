# API

The API is how people and other systems work with Urban Green's operational data. It is built with FastAPI, talks to Postgres through SQLAlchemy and is tested with pytest.

## Structure

```
api/
├── main.py              # creates the app, checks settings at startup, includes the routers
├── config.py            # settings from environment variables starting with API_
├── db.py                # SQLAlchemy engine and one session per request
├── seed.py              # loads users_export.csv, safe to run again
├── routers/             # HTTP: paths, status codes, request and response handling
├── services/            # logic, independent of HTTP and of SQLAlchemy
├── data_access/         # the only code that runs SQL queries
├── schemas/             # Pydantic models for request and response bodies
├── tests/               # unit tests, no database needed
│   ├── conftest.py      # shared fixtures: test client, clean state after each test
│   ├── fake_*_store.py  # in-memory test stores
│   └── test_*.py        # endpoint, service, repository and other tests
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
| `API_JWT_SECRET` | Secret that signs login tokens, at least 32 characters. Generate one with `openssl rand -hex 32`. |
| `API_JWT_EXPIRE_MINUTES` | How long a token stays valid. The default is 30. |
| `API_PORT` | Port on which Docker Compose exposes the API on the host. The default is 8000. |

Settings are checked when the app starts. Without `API_DATABASE_URL` or without a valid `API_JWT_SECRET`, the API stops right away with a validation error naming the missing setting. The seed needs only `API_DATABASE_URL`, so it never holds the token secret.

## Run

### With Docker Compose

From the repository root:

```bash
docker compose up -d --build
docker compose ps
```

The API starts only once `postgres-operational-db` is healthy and the `api-seed` service has finished successfully. It has its own health check, so `docker compose ps` shows `fastapi-operational-api` as `healthy` once `/health` answers.

- Health: http://localhost:8000/health
- Interactive docs: http://localhost:8000/docs

Logs:

```bash
docker compose logs fastapi-operational-api
```

### Locally, outside Docker

Postgres has to be running. Run it from the repository root. If the API container is running too, stop it first (`docker compose stop fastapi-operational-api`) or add `--port 8001`, because both use port 8000. Outside Docker the database is reached through `localhost` and `POSTGRES_PORT`, not through the service name:

```bash
API_DATABASE_URL="postgresql+psycopg://<user>:<password>@localhost:<POSTGRES_PORT>/<database>" \
API_JWT_SECRET="<at least 32 characters>" \
uv run fastapi dev api/main.py
```
## Authentication

`POST /v1/auth/login` takes an email (sent as `username`) and a password as form data and returns a signed token with an expiry:

```json
{"access_token": "...", "token_type": "bearer", "expires_in": 1800}
```

Send it as `Authorization: Bearer <token>`. Every endpoint under `/v1` needs it except login. `/health` and the docs need none. A missing, malformed, tampered, expired or wrongly signed token gets a 401. A wrong email and a wrong password get the same 401, so the answer doesn't say which one was wrong.

In the docs at `/docs`, click **Authorize**, enter the email as `username` and the password, and leave the client fields empty.

- **A dependency, not middleware.** The check is one dependency on the `/v1` router. Middleware can't give the docs their Authorize button, and it would need a list of open paths where one mistake leaves an endpoint open.
- **The token isn't looked up in the database.** The API checks the signature and the expiry only, so it stays stateless. A token can't be taken back once it's issued, so it stays valid until it expires, even if the user is deleted. That is why the lifetime is short.
- **The token holds only the user id and the expiry.** It is signed, not encrypted, so anyone can read it. The algorithm is fixed to HS256 in code and never read from the token.
- **Passwords** are stored only as Argon2id hashes, each with its own salt. Passwords, tokens and the secret are never logged.

## Seeding users

`users_export.csv` has plain-text passwords, so the API loads it and hashes them itself, with the same code the login checks. The `api-seed` service in `docker-compose.yaml` runs `python -m api.seed` after Postgres is healthy, and the API starts only if it succeeded.

- It creates only users whose email doesn't exist yet, so running it again changes nothing and doesn't undo a changed password.
- Each user gets a permission row for their role. An admin has one row with no farm, an operator one row, and a manager one row per farm.
- `created_at` and `updated_at` are the time of the seed, and `is_deleted` is false, like the rows the init scripts load.
- A role or farm name that doesn't exist stops the seed with a clear message and nothing is written. So does a manager or operator without a farm, because a permission with no farm means every farm.
- Emails are trimmed and lowercased when users are seeded and when they log in, so capitals or a trailing space don't cause a 401.

To run it outside Docker, from the repository root: `uv run python -m api.seed`.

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

Interactive docs: http://localhost:8000/docs

### Conventions

- **Lists** return `{"items", "total", "limit", "offset"}`. `limit` defaults to 50 (maximum 100). Filters: farms by `city_id`, `infrastructure_type_id`, `growing_system_type_id`, `name`; sensors by `farm_id`, `sensor_type_id`; crops by `category_id`, `name`. Harvests are filtered by `farm_id`, `crop_id`, `quality_grade_id` and a time range (`harvested_from`, `harvested_to`, both inclusive) and sorted with `sort` (see Harvests below).
- **Errors** always look like `{"error": {"code", "message", "details"}}`: 401 missing or invalid token or wrong credentials, 404 missing, 409 duplicate name or serial number, 422 invalid input or unknown reference.
- **Updates** are `PATCH` and change only the fields sent. A sensor's farm cannot be changed.
- **Deleting** marks `is_deleted` and keeps the row. Deleted rows are hidden from every ORM query by default (`data_access/soft_delete.py`). Deleting a farm also deletes its sensors. The names and serial numbers of deleted rows stay reserved.
- **Timestamps** are UTC epoch seconds everywhere. `created_at` and `updated_at` are set by the API. The only time a client sends is a harvest's `harvested_at`.

### Harvests

A harvest has two times:

- `harvested_at` is when the crop was harvested. The client sends it, and it can't be later than the moment the harvest is recorded, so a time in the future is rejected with 422.
- `created_at` is when the harvest was recorded in the API. The API sets it.

Harvests stay as history when their farm, crop or quality grade is deleted. They are still listed and returned, and the response marks that farm, crop or grade with `"deleted": true`. A new harvest or an update must point to a farm, crop and grade that are not deleted.

`sort` takes `harvested_at`, `weight_kg` or `created_at`, with a leading `-` for descending. The default is `-harvested_at`, newest first. Harvests with the same value are ordered by `id` in the same direction, so pages never overlap.

The list is backed by two partial indexes in `services/postgres/db/init/04_create_indexes.sql`, `(harvested_at DESC, id DESC)` and `(weight_kg DESC, id DESC)`, both `WHERE is_deleted IS false`. They match the order and the deleted-row condition that the API sends, so the first page is read straight from the index instead of sorting the whole table. With about 50,000 harvests every list request answers in under 50 ms. The condition is written as `IS false` because that is what SQLAlchemy sends, and Postgres uses a partial index only when the query's condition matches it.

## Bruno

`api/bruno/` holds a Bruno collection. Open it in Bruno, choose the `local` environment and run the collection. `auth/Log in` saves the token, and every other request inherits it from the collection, so run it in order: the requests need the token and the ids saved by earlier ones. Update the matching `.bru` file whenever an endpoint changes.

## Tests

From the repository root:

```bash
uv run pytest
```

The tests never need a running database. In a test, FastAPI's `dependency_overrides` replace the data-access layer with a fake, so routers and services are tested on their own. The `client` fixture in `tests/conftest.py` is logged in, because it replaces the token check, so endpoint tests stay simple. `anonymous_client` has no override and the authentication tests use it to check every kind of invalid token and that each `/v1` route returns 401 without one. Both clear every override and the cached settings after each test, so no test depends on state another one left behind.

## Coverage

`uv run pytest` measures coverage and fails below 90%. The threshold is set once in `pyproject.toml`, so local runs and CI apply the same rule. The report in the terminal lists the lines that no test runs.

`api/data_access/`, `api/db.py` and `api/seed.py` are left out of the coverage figure. The first two are the only code that talks to SQLAlchemy and a unit test without a database can't show that a SQL query is right. `seed.py` only wires the seed together and its logic is tested in `services/seed_users.py`. Business logic is kept out of them, so leaving them out hides nothing that matters. Their queries are checked by hand against the seeded database. The harvest queries are also tested in `tests/test_harvest_repository.py`, which runs the real repository on an in-memory SQLite database. The tests in `api/tests/` are left out too, since they are part of the `api` package but are not application code.

## CI

Every pull request to `main` runs the `test` job in `.github/workflows/lint.yaml`. It fails when a test fails or coverage drops below 90%.
