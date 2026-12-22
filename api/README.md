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

The first time, copy the example settings and give `API_JWT_SECRET` a value of your own. The API refuses to start without one, or with one shorter than 32 characters:

```bash
cp .env.example .env
uv run python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Paste the printed value after `API_JWT_SECRET=` in `.env`. Never commit `.env`.

Then, from the repository root:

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

The init scripts in `services/postgres/db/init/` run only on an empty database, and they are copied into the Postgres image. After changing one, rebuild the image and start from an empty database:

```bash
docker compose down -v
docker compose up -d --build
```

`down -v` deletes the local data. The seed step loads the users again.

### Locally, outside Docker

Postgres has to be running. Run it from the repository root. If the API container is running too, stop it first (`docker compose stop fastapi-operational-api`) or add `--port 8001`, because both use port 8000. Outside Docker the database is reached through `localhost` and `POSTGRES_PORT`, not through the service name:

```bash
API_DATABASE_URL="postgresql+psycopg://<user>:<password>@localhost:<POSTGRES_PORT>/<database>" \
API_JWT_SECRET="<your secret from .env>" \
uv run fastapi dev api/main.py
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

The token is a JWT signed with HS256 and `API_JWT_SECRET`. It holds only `sub` (the user id), `iat` and `exp`. Anyone who has it can read it, so it carries nothing private. A token lives 15 minutes by default. The user and active authorization grants are checked on each protected request.

Every endpoint under `/v1` except login needs `Authorization: Bearer <token>`. A missing, malformed, tampered or expired token, or one whose user was deactivated, is a `401` with `WWW-Authenticate: Bearer`. `/health` needs no token.

In http://localhost:8000/docs, click **Authorize**, enter an email and `urbangreen`, and every request after that sends the token.

To try each role, log in as one of the seeded users:

| Role | User | Farms |
|---|---|---|
| Admin | `erika.beckmann@urbangreen.de` | all |
| Manager | `wilfriede.ackermann@urbangreen.de` | UG Farm 001 to 016 |
| Operator | `gottlob.reuter@urbangreen.de` | UG Farm 001 |

### Managing users

Only admins manage users, through `/v1/users`. Managers and operators get `403`.

| Endpoint | Does |
|---|---|
| `GET /v1/users` | Lists active users. `?deactivated=true` lists deactivated ones. |
| `POST /v1/users` | Creates a user with a password and their roles. |
| `GET /v1/users/{id}` | Shows a user, active or deactivated. |
| `PUT /v1/users/{id}/grants` | Replaces all of the user's roles and farms. |
| `DELETE /v1/users/{id}` | Deactivates the user. |
| `POST /v1/users/{id}/reactivate` | Gives a deactivated user their account back, with a new password and new roles. |

A user holds one role per farm and can hold different roles on different farms, for example manager on one farm and operator on another. Roles are sent and returned as a list of `{"role", "farm_id"}`. The list is checked as a whole:

- an admin has a single grant, with no farm, and no other role
- every other role needs a farm, and the farm must exist
- a farm appears at most once, so it has one role
- a user is an operator on at most one farm

Decisions:

- **Passwords** are hashed with the same code as the seed step (`services/passwords.py`). They need 15 to 128 characters and nothing else, following OWASP. Leading or trailing spaces are refused, because the request schema would strip them and the password would never match at login. No response contains a password or a hash.
- **Emails** are not case sensitive. The API stores them in lower case, and the database refuses anything else (`CHECK (email = lower(email))` in `03_create_user_tables.sql`).
- **Deactivating** sets `is_deleted` on the user and on their grants. The user can't log in, and a token they already hold stops working on the next request, because every request loads the user and their grants from the database.
- **Changes to roles** take effect on the user's next request, for the same reason. The token never carries roles.
- **There is always at least one admin.** An admin can't deactivate themselves or change their own roles (`409`), and the last active admin can't be deactivated or lose the admin role. That check locks the admin grants (`SELECT ... FOR UPDATE`) until the change is saved, so when two admins remove each other at the same moment, the second request waits, sees the first one's change and is refused.
- **A returning person gets their old account back** through `reactivate`, with a new password and new roles. The old password and the removed grants stay gone. The email of a deactivated account stays reserved, so creating a new account with it answers `409` and names the account to reactivate.
- **A page of users loads the grants of the whole page in one query.**

## Authorization

Authentication identifies the caller. Authorization determines which
actions the authenticated caller may perform and on which resources.

### Permission matrix

| Role | Farms | Sensors | Crops | Harvests | Users |
|---|---|---|---|---|---|
| Admin | Full access | Full access | Full access | Full access | Full access |
| Manager | Read assigned farms | Read assigned farms' sensors | Read all | Read assigned farms' harvests | No access |
| Operator | Read assigned farm | No access | Read all | Full access on assigned farm | No access |

Full access includes reading, creating, updating and deleting resources.

All three roles may read cities, crop categories, infrastructure types,
growing system types and quality grades. Only admins and managers may
read sensor types. Crops and reference values are not scoped to farms.

### Authorization design

Active role and farm assignments are loaded from `user_permissions`
and `roles` for every authenticated request. Deleted permissions and
roles are ignored. An admin assignment has no farm, while manager and
operator assignments refer to specific farms.

The JWT contains the user identity, not authorization grants. Changes
to permissions therefore affect subsequent requests even when the
caller continues to use an existing valid token.

The permission matrix lives in `services/authorization.py`.
Protected endpoints declare their resource and action with
`@requires(Resource, Action)`, implemented in
`routers/authorization.py`. The protected router enforces this
requirement globally and denies access if a declaration is missing.

Services receive the authorized farm scope through dependency
injection. Repository queries apply that scope in SQL, before counting
and pagination. Client-supplied filters can narrow the scope but cannot
expand it.

Harvest creation and updates also validate the destination farm.
Harvest updates and soft deletes include the farm scope in their SQL
mutation conditions.

Historical harvests of deleted farms remain visible to users with
active assignments to those farms.

### Authorization errors

| Situation | Response |
|---|---|
| Missing, invalid or expired authentication | `401 Unauthorized` |
| The caller's role does not permit the action | `403 Forbidden` |
| A requested resource is missing or outside the caller's farm scope | `404 Not Found` |
| A harvest request body references a farm outside the caller's scope | `422 Unprocessable Content` |
| A list filter targets a farm outside the caller's scope | `200 OK` with an empty page |

Returning 404 for out-of-scope target resources avoids revealing
whether resources outside a user's assigned farms exist. A 403 is
used when the caller is not permitted to perform the requested
action at all.

Farm references in request bodies are validated consistently with
other references. An unavailable or out-of-scope farm reference
returns 422 with the same validation error as an unknown farm.

## Resources

| Resource | Endpoints |
|---|---|
| Login | `POST /auth/login`, the only one that needs no token |
| Farms | `GET/POST /farms`, `GET/PATCH/DELETE /farms/{id}` |
| Sensors | `GET/POST /sensors`, `GET/PATCH/DELETE /sensors/{id}` |
| Crops | `GET/POST /crops`, `GET/PATCH/DELETE /crops/{id}` |
| Harvests | `GET/POST /harvests`, `GET/PATCH/DELETE /harvests/{id}` |
| Reference values (read-only) | `GET /sensor-types`, `/crop-categories`, `/infrastructure-types`, `/growing-system-types`, `/cities`, `/quality-grades` |
| Users (admins only) | `GET/POST /users`, `GET/DELETE /users/{id}`, `PUT /users/{id}/grants`, `POST /users/{id}/reactivate` |

Interactive docs: http://localhost:8000/docs

### Conventions

- **Lists** return `{"items", "total", "limit", "offset"}`. `limit` defaults to 50 (maximum 100). Filters: farms by `city_id`, `infrastructure_type_id`, `growing_system_type_id`, `name`; sensors by `farm_id`, `sensor_type_id`; crops by `category_id`, `name`. Harvests are filtered by `farm_id`, `crop_id`, `quality_grade_id` and a time range (`harvested_from`, `harvested_to`, both inclusive) and sorted with `sort` (see Harvests below).
- **Errors** always look like `{"error": {"code", "message", "details"}}`: 401 no valid token, 403 forbidden, 404 missing or outside scope, 409 duplicate name, serial number or email, or an admin changing their own account, 422 invalid input or unknown reference.
- **Updates** are `PATCH` and change only the fields sent. A sensor's farm cannot be changed.
- **Deleting** marks `is_deleted` and keeps the row. Deleted rows are hidden from every ORM query by default (`data_access/soft_delete.py`). Deleting a farm also deletes its sensors. The names and serial numbers of deleted rows stay reserved.
- **Timestamps** are UTC epoch seconds everywhere. `created_at` and `updated_at` are set by the API. The only time a client sends is a harvest's `harvested_at`.

### Harvests

A harvest has two times:

- `harvested_at` is when the crop was harvested. The client sends it, and it can't be later than the moment the harvest is recorded, so a time in the future is rejected with 422.
- `created_at` is when the harvest was recorded in the API. The API sets it.

Harvests stay as history when their farm, crop or quality grade is deleted. They are still listed and returned, and the response marks that farm, crop or grade with `"deleted": true`. A new harvest must point to active references. Any reference changed by an update must also point to an active resource.

`sort` takes `harvested_at`, `weight_kg` or `created_at`, with a leading `-` for descending. The default is `-harvested_at`, newest first. Harvests with the same value are ordered by `id` in the same direction, so pages never overlap.

The list is backed by two partial indexes in `services/postgres/db/init/04_create_indexes.sql`, `(harvested_at DESC, id DESC)` and `(weight_kg DESC, id DESC)`, both `WHERE is_deleted IS false`. They match the order and the deleted-row condition that the API sends, so the first page is read straight from the index instead of sorting the whole table. With about 50,000 harvests every list request answers in under 50 ms. The condition is written as `IS false` because that is what SQLAlchemy sends, and Postgres uses a partial index only when the query's condition matches it.

## Bruno

`api/bruno/` holds a Bruno collection. Open it in Bruno, choose the `local` environment and run a folder. Update the matching `.bru` file whenever an endpoint changes. The `auth` folder runs first: `Log in` saves the token, and every other request sends it through the collection's Bearer auth.

The `users` folder runs as an admin. It creates a user with a new email each time, gives them roles on two farms, checks that an operator on two farms is refused, deactivates them, checks that they can no longer log in, and reactivates them.

### Testing authorization

Use the existing `Log in` request with the desired seeded user's
credentials before running an authorization folder.

- `authorization/manager/`: run as a manager.
- `authorization/operator/`: run as an operator.

Configure the following local Bruno environment variables:

- `authorizationOutsideFarmId`: an existing farm not assigned to the
  authenticated user.
- `authorizationHarvestId`: an existing harvest belonging to the
  operator's assigned farm.

Run the operator's rejected write requests only while authenticated
as an operator. An admin is permitted to perform those operations.

## Tests

From the repository root:

```bash
uv run pytest
```

The tests never need a running PostgreSQL server. In a test, FastAPI's `dependency_overrides` replace the data-access layer with a fake, so routers and services are tested on their own. The `client` fixture in `tests/conftest.py` clears every override and the cached settings after each test, so no test depends on state another one left behind. Most endpoint tests run as a signed-in admin stand-in. `test_auth_endpoints.py` removes it to check the real token check, and `test_seed.py` runs the seed step against SQLite. `test_authorization_endpoints.py` exercises real JWT login, the complete permission matrix and farm scoping through the actual repositories using an isolated SQLite database. `test_user_service.py` checks the rules for users and roles with a fake store, and `test_user_endpoints.py` checks every `/v1/users` endpoint, including the `403` for managers and operators.

## Coverage

`uv run pytest` measures coverage and fails below 90%. The threshold is set once in `pyproject.toml`, so local runs and CI apply the same rule. The report in the terminal lists the lines that no test runs.

`api/data_access/` and `api/db.py` are left out of the coverage figure. They are the only code that talks to SQLAlchemy, and a unit test without a database can't show that a SQL query is right. Business logic is kept out of them, so leaving them out hides nothing that matters. Repository queries are tested using isolated SQLite databases in `tests/test_user_repository.py`, `tests/test_farm_sensor_repository.py`, `tests/test_harvest_repository.py` and `tests/test_authorization_endpoints.py`. The tests in `api/tests/` are left out too, since they are part of the `api` package but are not application code.

## CI

Every pull request to `main` runs the `test` job in `.github/workflows/lint.yaml`. It fails when a test fails or coverage drops below 90%.