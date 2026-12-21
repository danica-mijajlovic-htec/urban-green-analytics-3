# API

The API is how people and other systems work with Urban Green's operational data. It is built with FastAPI, talks to Postgres through SQLAlchemy and is tested with pytest.

## Structure

```
api/
├── main.py              # creates the app, checks settings at startup, includes the routers
├── config.py            # settings from environment variables starting with API_
├── db.py                # SQLAlchemy engine and one session per request
├── models.py            # SQLAlchemy models, one per table
├── seed.py              # loads the users and their permissions from the CSV
├── exceptions.py        # errors the API reports to clients
├── error_handlers.py    # turns those errors into the common error body
├── routers/             # HTTP: paths, status codes, request and response handling
├── services/            # logic, independent of HTTP and of SQLAlchemy
├── data_access/         # the only code that runs SQL queries
├── schemas/             # Pydantic models for request and response bodies
├── tests/               # unit tests, no database needed
│   ├── conftest.py      # shared fixtures: test client, clean state after each test
│   ├── fake_*.py        # in-memory stand-ins for the data-access layer
│   └── test_*.py        # one file per resource or module, plus the permission matrix and farm scoping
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

### Roles and farm access

`user_permissions` gives a user a role on a farm and a row with no farm means every farm, but only for admins. A user can be a manager on one farm and an operator on another and gets what the role on that farm allows. Roles are read on every request, so a change applies at once.

| Resource | Admin | Manager | Operator |
|---|---|---|---|
| Farms | full | read | read |
| Sensors | full | read | none |
| Crops | full | read | read |
| Harvests | full | read | full |
| Reference values | read | read | read, no sensor types |

The matrix lives in `POLICY` in `api/services/authorization.py` and anything not listed there is refused. The rule is chosen by the first path segment after `/v1`, so a nested route such as `/v1/farms/{id}/sensors` needs its own entry.

- `403`: no role of yours allows this, or your role on that farm is read-only.
- `404`: the farm, sensor or harvest is outside your farms. It looks like a missing one, so sequential ids don't reveal which exist. Writing a harvest to a farm you can't see gives the same `422` as an unknown farm.
- Lists, counts and filters only cover your farms, because the limit is part of the query. Any model with a `farm_id` is limited automatically and sees no farms until added to SCOPED_RESOURCES.
- Operators get no sensor data, so sensor types are the one reference list they can't read. Crops belong to no farm and aren't scoped.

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
- **Errors** always look like `{"error": {"code", "message", "details"}}`: 401 no valid token, 403 your role does not allow it, 404 missing, 409 duplicate name or serial number, 422 invalid input or unknown reference.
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

`api/bruno/` holds a Bruno collection. Open it in Bruno, choose the `local` environment and run a folder. Update the matching `.bru` file whenever an endpoint changes. The `auth` folder runs first: `Log in` signs in as `loginEmail` from the environment (an admin in the seed) and saves the token. The `authorization` folder has an `operator` and a `manager` folder, and each logs in as that role and checks what it is refused. Set `operatorEmail`, `managerEmail` and `otherFarmId` (a farm that isn't the operator's) in the environment.

## Tests

From the repository root:

```bash
uv run pytest
```

The tests never need a running database. In a test, FastAPI's `dependency_overrides` replace the data-access layer with a fake, so routers and services are tested on their own. The `client` fixture in `tests/conftest.py` clears every override and the cached settings after each test, so no test depends on state another one left behind. Most tests run as a signed-in stand-in user. `test_auth_endpoints.py` removes it to check the real token check, `test_seed.py` runs the seed step against SQLite and`test_scope_endpoints.py` checks what each role sees and changes, on in-memory SQLite.

## Coverage

`uv run pytest` measures coverage and fails below 90%. The threshold is set once in `pyproject.toml`, so local runs and CI apply the same rule. The report in the terminal lists the lines that no test runs.

`api/data_access/` and `api/db.py` are left out of the coverage figure. They are the only code that talks to SQLAlchemy, and a unit test without a database can't show that a SQL query is right. Business logic is kept out of them, so leaving them out hides nothing that matters. Their queries are checked by hand against the seeded database. The harvest queries are also tested in `tests/test_harvest_repository.py`, which runs the real repository on an in-memory SQLite database. The farm filter in `data_access/farm_scope.py` is tested through the API in `test_scope_endpoints.py`. The tests in `api/tests/` are left out too, since they are part of the `api` package but are not application code.

## CI

Every pull request to `main` runs the `test` job in `.github/workflows/lint.yaml`. It fails when a test fails or coverage drops below 90%.