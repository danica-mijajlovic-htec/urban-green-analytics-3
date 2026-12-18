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
| `API_JWT_SECRET` | Secret that signs and checks login tokens, at least 32 characters, with no default. Generate one with `uv run python -c "import secrets; print(secrets.token_urlsafe(48))"`. |
| `API_ACCESS_TOKEN_MINUTES` | Minutes a login token stays valid. The default is 15. |

Settings are checked when the app starts. Without `API_DATABASE_URL` the API stops right away with a validation error naming the missing setting. The same goes for a missing `API_JWT_SECRET` or one shorter than 32 characters.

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

## Users and login

### Seeding the users

The users come from `data/users_export.csv`. The `api-seed` service in Docker Compose loads them: it runs `python -m api.seed` from the API image once the database is healthy, then exits, and the API starts only after it finished successfully. So a fresh database gets every user with no manual step, and a broken seed stops the API from starting instead of hiding the problem.

The seed step:

- hashes every password with Argon2id (`services/passwords.py`, shared with login), so the database never holds a plain-text password
- writes every user and their farm permissions in one transaction, with one `created_at` and `updated_at` for the whole run, like the init scripts
- stores emails in lower case
- skips users whose email already exists, deleted ones included, so running it again changes nothing
- checks every role and farm name before it writes anything, and stops with the list of problems if one is unknown or deleted

`api-seed` gets only `API_DATABASE_URL`: it reads `DatabaseSettings`, so it never holds the token-signing secret. The CSV is mounted read-only into `api-seed` only, so the API container never holds the file with the plain-text passwords. Every seeded user has the development password `urbangreen`. Seed data like this belongs on developer machines only.

### Logging in

`POST /v1/auth/login` takes a form with `username` (the email, in any case) and `password`, as OAuth2 requires, and returns `{"access_token", "token_type": "bearer", "expires_in"}`. A wrong email and a wrong password get the same `401`, and both take as long, since an unknown email is still checked against a dummy hash.

The token is a JWT signed with HS256 and `API_JWT_SECRET`. It holds only `sub` (the user id), `iat` and `exp`. Anyone who has it can read it, so it carries nothing private. A token can't be taken back once it is issued, so it lives 15 minutes by default.

Every endpoint under `/v1` except login needs `Authorization: Bearer <token>`. A missing, malformed, tampered or expired token, or one whose user was deleted, is a `401` with `WWW-Authenticate: Bearer`. `/health` needs no token.

In http://localhost:8000/docs, click **Authorize**, enter an email and `urbangreen`, and every request after that sends the token.

## Access rules

Logging in says who the caller is. Every request is then checked against what their roles allow:

| Role | Farms | Sensors | Crops | Harvests |
|---|---|---|---|---|
| Admin | full | full | full | full |
| Manager | read, their farms | read, their farms | read | read, their farms |
| Operator | read, their farm | none | read | full, their farm |

A user can hold different roles on different farms, for example manager on one farm and operator on another. What they may do is worked out per farm from all their rows in `user_permissions`, and an admin row (no farm) means every farm.

The rules live in one place, `api/authorization.py`. Three checks use them:

- **Role.** Every router is included in `main.py` with `allow(resource)`, which lets a `GET` through only if one of the caller's roles may read the resource, and any other method only if one may write it. Otherwise the answer is `403`. A resource missing from the matrix is refused, so a new router can't skip the check.
- **Farm.** The farm, sensor and harvest repositories are built with the farms the caller may read, and add `farm_id IN (...)` to every list, count and single lookup. Scoping happens in SQL, so `total` and paging never count other farms' rows.
- **Writing harvests.** The harvest service also knows the farms the caller may write, so someone who can read a farm but not write to it can't create, change or delete its harvests.

What a caller gets when something is outside their reach:

| Case | Answer | Why |
|---|---|---|
| Their roles never allow the action, such as an operator on `/v1/sensors` | `403` | Everyone knows these endpoints exist, so refusing reveals nothing. |
| A row they can read but not change, such as a manager editing a harvest | `403` | They can already see it. |
| A row on a farm they can't see | `404` | It looks exactly like a row that doesn't exist, so ids can't be probed. |
| A `farm_id` they can't see in a body | `422` | The same answer as a farm that doesn't exist. |
| A `farm_id` they can't see in a filter | `200`, empty list | The same answer as a farm that doesn't exist. |

Crops belong to no farm, so everyone reads all of them and only admins change them. Reference lists, sensor types included, are readable by every signed-in user: they hold no farm data, and which value a farm or sensor uses is visible only through that farm or sensor.

## Resources

| Resource | Endpoints |
|---|---|
| Login | `POST /auth/login`, the only one that needs no token |
| Farms | `GET/POST /farms`, `GET/PATCH/DELETE /farms/{id}` |
| Sensors | `GET/POST /sensors`, `GET/PATCH/DELETE /sensors/{id}` |
| Crops | `GET/POST /crops`, `GET/PATCH/DELETE /crops/{id}` |
| Harvests | `GET/POST /harvests`, `GET/PATCH/DELETE /harvests/{id}` |
| Reference values (read-only) | `GET /sensor-types`, `/crop-categories`, `/infrastructure-types`, `/growing-system-types`, `/cities`, `/quality-grades` |

Interactive docs: http://localhost:8000/docs

### Conventions

- **Lists** return `{"items", "total", "limit", "offset"}`. `limit` defaults to 50 (maximum 100). Filters: farms by `city_id`, `infrastructure_type_id`, `growing_system_type_id`, `name`; sensors by `farm_id`, `sensor_type_id`; crops by `category_id`, `name`. Harvests are filtered by `farm_id`, `crop_id`, `quality_grade_id` and a time range (`harvested_from`, `harvested_to`, both inclusive) and sorted with `sort` (see Harvests below).
- **Errors** always look like `{"error": {"code", "message", "details"}}`: 401 no valid token, 403 not allowed for the caller's roles, 404 missing or on a farm they can't see, 409 duplicate name or serial number, 422 invalid input or unknown reference.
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

`api/bruno/` holds a Bruno collection. Open it in Bruno, choose the `local` environment and run a folder. Update the matching `.bru` file whenever an endpoint changes. The `auth` folder runs first: `Log in` saves the token, and every other request sends it through the collection's Bearer auth.

## Tests

From the repository root:

```bash
uv run pytest
```

The tests never need a running database. In a test, FastAPI's `dependency_overrides` replace the data-access layer with a fake, so routers and services are tested on their own. The `client` fixture in `tests/conftest.py` clears every override and the cached settings after each test, so no test depends on state another one left behind. Most tests run as a signed-in stand-in user. `test_auth_endpoints.py` removes it to check the real token check, and `test_seed.py` runs the seed step against SQLite. `test_authorization_matrix.py` checks every cell of the access matrix through HTTP and the real repositories, with an admin, a manager of two farms, an operator and a user with different roles on different farms.

## Coverage

`uv run pytest` measures coverage and fails below 90%. The threshold is set once in `pyproject.toml`, so local runs and CI apply the same rule. The report in the terminal lists the lines that no test runs.

`api/data_access/` and `api/db.py` are left out of the coverage figure. They are the only code that talks to SQLAlchemy, and a unit test without a database can't show that a SQL query is right. Business logic is kept out of them, so leaving them out hides nothing that matters. Their queries are checked by hand against the seeded database. The harvest queries are also tested in `tests/test_harvest_repository.py`, which runs the real repository on an in-memory SQLite database. The tests in `api/tests/` are left out too, since they are part of the `api` package but are not application code.

## CI

Every pull request to `main` runs the `test` job in `.github/workflows/lint.yaml`. It fails when a test fails or coverage drops below 90%.