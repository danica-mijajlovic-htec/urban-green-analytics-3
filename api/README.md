# API

The API is how people and other systems work with Urban Green's operational data. It is built with FastAPI, talks to Postgres through SQLAlchemy and is tested with pytest.

## Structure

```
api/
├── main.py              # creates the app, checks settings at startup, includes the routers
├── config.py            # settings from environment variables starting with API_
├── db.py                # SQLAlchemy engine and one session per request
├── seed.py              # loads users_export.csv into the user tables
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
| `API_JWT_SECRET` | Secret that signs access tokens, at least 32 characters. Generate one with `openssl rand -hex 32`. Only the API gets it, not the seed step. |
| `API_JWT_EXPIRE_MINUTES` | How long an access token is valid, 1 to 60 minutes. The default is 15. |

Settings are checked when the app starts. Without `API_DATABASE_URL` or a valid `API_JWT_SECRET` the API stops right away with a validation error naming the missing setting.

## Run

### With Docker Compose

From the repository root:

```bash
docker compose up -d --build
docker compose ps
```

The API starts only once `postgres-operational-db` is healthy and the user seed has finished. It has its own health check, so `docker compose ps` shows `fastapi-operational-api` as `healthy` once `/health` answers.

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
API_JWT_SECRET="$(openssl rand -hex 32)" uv run fastapi dev api/main.py
```

## Health endpoint

`GET /health` runs `SELECT 1` against the database.

| Database | Status | Body |
|---|---|---|
| reachable | `200` | `{"status": "ok", "database": "reachable"}` |
| unreachable | `503` | `{"status": "unavailable", "database": "unreachable"}` |

A connection attempt gives up after 3 seconds, so `/health` answers `503` quickly even when the database host doesn't respond. When the check fails, the reason (wrong password, wrong host, database down) is logged.


## Users and the seed step

The accounts come from `data/users_export.csv`, with each user's role and assigned farms. The `fastapi-operational-user-seed` service loads them with `python -m api.seed` and exits. `docker compose up` runs it once Postgres is healthy, and the API starts only after it finished successfully, so a fresh database gets its users without manual steps.

The users are loaded by the API code rather than by the Postgres init scripts because every password is hashed with Argon2 on the way in, with the same code the login uses to check it. The plain-text passwords from the CSV are never stored.

Running the seed again changes nothing. A user that already exists, matched by email, is left as it is and is not hashed again, and a permission is added only if the user doesn't have it yet. Deleted users and permissions count as existing, so the seed doesn't bring them back. All rows are committed together, so a row with an unknown role or farm stops the seed and leaves the tables unchanged. Only admins get a permission with no farm, which means every farm, so an admin with assigned farms or any other user without them also stops the seed.

Seeded rows get `created_at` and `updated_at` set to the time of the seed and `is_deleted` set to false, like the rows the init scripts load. The seed only needs the database URL, so its container doesn't get the token signing secret.

## Authentication

Every endpoint except `GET /health` and `POST /v1/auth/login` needs a valid access token.

1. Log in with `POST /v1/auth/login`. It takes a form, not JSON, as OAuth2 expects: the email goes in `username`. It returns `{"access_token", "token_type": "bearer", "expires_in"}`.
2. Send the token with every request as `Authorization: Bearer <token>`.

In the interactive docs, click **Authorize**, enter an email and password, and the docs send the token with every request. Every seeded user has the development password `urbangreen`.

A token is a JWT signed with HS256 and `API_JWT_SECRET`. It holds only the user's id (`sub`), when it was issued (`iat`) and when it expires (`exp`). Anyone holding a token can read these, so nothing private goes into it. The API checks the signature and the expiry and doesn't look anything up, so it stays stateless. A token can't be taken back once issued, which is why it expires after 15 minutes by default.

A wrong email and a wrong password get the same 401, and an unknown email is checked against a dummy hash, so neither the message nor the response time shows which one was wrong. A missing, malformed, tampered or expired token also gets 401, in the usual error format and with `WWW-Authenticate: Bearer`.

Tokens use [PyJWT](https://pyjwt.readthedocs.io/) and passwords [pwdlib](https://frankie567.github.io/pwdlib/) with Argon2. Both are maintained and are what the FastAPI documentation uses. Older tutorials use `python-jose` and `passlib`, which are no longer maintained.


## Resources

| Resource | Endpoints |
|---|---|
| Farms | `GET/POST /farms`, `GET/PATCH/DELETE /farms/{id}` |
| Sensors | `GET/POST /sensors`, `GET/PATCH/DELETE /sensors/{id}` |
| Crops | `GET/POST /crops`, `GET/PATCH/DELETE /crops/{id}` |
| Harvests | `GET/POST /harvests`, `GET/PATCH/DELETE /harvests/{id}` |
| Reference values (read-only) | `GET /sensor-types`, `/crop-categories`, `/infrastructure-types`, `/growing-system-types`, `/cities`, `/quality-grades` |
| Login (no token needed) | `POST /auth/login` |

Interactive docs: http://localhost:8000/docs

### Conventions

- **Lists** return `{"items", "total", "limit", "offset"}`. `limit` defaults to 50 (maximum 100). Filters: farms by `city_id`, `infrastructure_type_id`, `growing_system_type_id`, `name`; sensors by `farm_id`, `sensor_type_id`; crops by `category_id`, `name`. Harvests are filtered by `farm_id`, `crop_id`, `quality_grade_id` and a time range (`harvested_from`, `harvested_to`, both inclusive) and sorted with `sort` (see Harvests below).
- **Errors** always look like `{"error": {"code", "message", "details"}}`: 404 missing, 409 duplicate name or serial number, 422 invalid input or unknown reference.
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

`api/bruno/` holds a Bruno collection. Open it in Bruno, choose the `local` environment and run the collection. The `auth` folder runs first: it logs in with `userEmail` and `userPassword` from the environment and saves the token, and every other request sends it through the collection's bearer auth. The `auth` folder also has two requests that expect a 401: a login with a wrong password, and **List farms without a token**, which sends no token on purpose. A token lasts 15 minutes, so run **Log in** again before running a single folder later. Update the matching `.bru` file whenever an endpoint changes.

## Tests

From the repository root:

```bash
uv run pytest
```

The tests never need a running database. In a test, FastAPI's `dependency_overrides` replace the data-access layer with a fake, so routers and services are tested on their own. The `client` fixture counts as logged in, so endpoint tests don't deal with tokens. `anonymous_client` sends no token and is used by `test_auth.py` to check login and every kind of invalid token. `test_seed.py` runs the seed on an in-memory SQLite database.

## Coverage

`uv run pytest` measures coverage and fails below 90%. The threshold is set once in `pyproject.toml`, so local runs and CI apply the same rule. The report in the terminal lists the lines that no test runs.

`api/data_access/` and `api/db.py` are left out of the coverage figure. They are the only code that talks to SQLAlchemy, and a unit test without a database can't show that a SQL query is right. Business logic is kept out of them, so leaving them out hides nothing that matters. Their queries are checked by hand against the seeded database. The harvest queries are also tested in `tests/test_harvest_repository.py`, which runs the real repository on an in-memory SQLite database. The tests in `api/tests/` are left out too, since they are part of the `api` package but are not application code.

## CI

Every pull request to `main` runs the `test` job in `.github/workflows/lint.yaml`. It fails when a test fails or coverage drops below 90%.