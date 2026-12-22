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
├── tests/               # unit and integration tests, no PostgreSQL server needed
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
| `API_ACCESS_TOKEN_MINUTES` | Maximum lifetime of an access token in minutes. The default is 15. |

Settings are checked when the app starts. Without `API_DATABASE_URL` the API stops right away with a validation error naming the missing setting. The same goes for a missing `API_JWT_SECRET` or one shorter than 32 characters.

## Run

### With Docker Compose

For a first-time local setup, copy `.env.example` to `.env` if
the file does not already exist:

```bash
test -f .env || cp .env.example .env
```

Fill in the PostgreSQL credentials and configure
`API_DATABASE_URL` using the same credentials and database name.

Inside Docker, the database host is `postgres-operational-db`
and the port is 5432.

Generate a JWT secret:

```bash
uv run --locked python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Set `API_JWT_SECRET` in `.env` to the generated value.
Never commit the actual `.env` file or share its secret.

From the repository root:

```bash
docker compose up -d --build
docker compose ps
```

The API starts only once `postgres-operational-db` is healthy and `api-seed` has completed successfully. It has its own health check, so `docker compose ps` shows `fastapi-operational-api` as `healthy` once `/health` answers.

- Health: http://localhost:8000/health
- Interactive docs: http://localhost:8000/docs

Logs:

```bash
docker compose logs fastapi-operational-api
```

Database initialization scripts run only on an empty data volume. Existing databases need the new email normalization CHECK constraint applied separately.

### Locally, outside Docker

Postgres has to be running. Run it from the repository root. If the API container is running too, stop it first (`docker compose stop fastapi-operational-api`) or add `--port 8001`, because both use port 8000. Outside Docker the database is reached through `localhost` and `POSTGRES_PORT`, not through the service name:

```bash
API_DATABASE_URL="postgresql+psycopg://<user>:<password>@localhost:<POSTGRES_PORT>/<database>" uv run --locked --env-file .env fastapi dev api/main.py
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

- hashes every password with Argon2id (`services/passwords.py`, shared with login and user creation), so the database never holds a plain-text password
- writes every user and their farm permissions in one transaction, with one `created_at` and `updated_at` for the whole run, like the init scripts
- normalizes emails by trimming whitespace and converting to lower case
- skips users whose email already exists, deleted ones included, so running it again changes nothing
- checks every role and farm name before it writes anything, and stops with the list of problems if one is unknown or deleted

`api-seed` gets only `API_DATABASE_URL`: it reads `DatabaseSettings`, so it never holds the token-signing secret. The CSV is mounted read-only into `api-seed` only, so the API container never holds the file with the plain-text passwords. Every seeded user has the development password `urbangreen`. Seed data like this belongs on developer machines only.

The seed step also applies the shared role and farm assignment validation rules.

### Logging in

`POST /v1/auth/login` takes a form with `username` (the email, in any case) and `password`, as OAuth2 requires, and returns `{"access_token", "token_type": "bearer", "expires_in"}`. A wrong email and a wrong password get the same `401`, and both take as long, since an unknown email is still checked against a dummy hash.

The token is a JWT signed with HS256 and `API_JWT_SECRET`. It holds `sub` (the user id), `iat`, `exp` and `cred`.
The `cred` claim binds the token to the user's current password
hash through HMAC-SHA256 with a separately derived key.
Neither the password nor its hash is included in the token. Anyone who has it can read it, so it carries nothing private. A token lives 15 minutes by default. The user and active authorization grants are checked on each protected request.

Every endpoint under `/v1` except login needs `Authorization: Bearer <token>`. A missing, malformed, tampered or expired token, or one whose user was deleted, is a `401` with `WWW-Authenticate: Bearer`. `/health` needs no token.

For local development, use the seeded admin account:

| Field | Value |
|---|---|
| Email | `erika.beckmann@urbangreen.de` |
| Password | `urbangreen` |

Example:

```bash
curl -X POST http://localhost:8000/v1/auth/login \
  --data-urlencode "username=erika.beckmann@urbangreen.de" \
  --data-urlencode "password=urbangreen"
```

In http://localhost:8000/docs, click **Authorize**, enter an email and `urbangreen`, and every request after that sends the token.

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

A user may have different roles on different farms, but only one active role per assigned farm. Authorization evaluates each farm assignment separately.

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
| Users | `GET/POST /users`, `GET/PATCH/DELETE /users/{id}`, `POST /users/reactivate` (admins only) |
| Farms | `GET/POST /farms`, `GET/PATCH/DELETE /farms/{id}` |
| Sensors | `GET/POST /sensors`, `GET/PATCH/DELETE /sensors/{id}` |
| Crops | `GET/POST /crops`, `GET/PATCH/DELETE /crops/{id}` |
| Harvests | `GET/POST /harvests`, `GET/PATCH/DELETE /harvests/{id}` |
| Reference values (read-only) | `GET /sensor-types`, `/crop-categories`, `/infrastructure-types`, `/growing-system-types`, `/cities`, `/quality-grades` |

Interactive docs: http://localhost:8000/docs

### Conventions

- **Lists** return `{"items", "total", "limit", "offset"}`. `limit` defaults to 50 (maximum 100). Filters: farms by `city_id`, `infrastructure_type_id`, `growing_system_type_id`, `name`; sensors by `farm_id`, `sensor_type_id`; crops by `category_id`, `name`. Harvests are filtered by `farm_id`, `crop_id`, `quality_grade_id` and a time range (`harvested_from`, `harvested_to`, both inclusive) and sorted with `sort` (see Harvests below).
- **Errors** always look like `{"error": {"code", "message", "details"}}`: 401 no valid token, 403 forbidden, 404 missing or outside scope, 409 conflict or duplicate unique value, 422 invalid input or unknown reference.
- **Updates** are `PATCH` and change only the fields sent. A sensor's farm cannot be changed.
- **Deleting** marks `is_deleted` and keeps the row. Deleted rows are hidden from every ORM query by default (`data_access/soft_delete.py`). Deleting a farm also deletes its sensors. The names and serial numbers of deleted rows stay reserved.
- **Timestamps** are UTC epoch seconds everywhere. `created_at` and `updated_at` are set by the API. The only time a client sends is a harvest's `harvested_at`.

### User management

Only admins can manage user accounts.

| Method | Endpoint | Purpose | Success |
|---|---|---|---|
| POST | `/v1/users` | Create an account and its permissions | 201 |
| GET | `/v1/users` | List active users with pagination | 200 |
| GET | `/v1/users/{id}` | Retrieve an active user | 200 |
| PATCH | `/v1/users/{id}` | Replace active user permissions | 200 |
| DELETE | `/v1/users/{id}` | Deactivate a user | 204 |
| POST | `/v1/users/reactivate` | Reactivate a user | 200 |

Managers and operators receive `403 Forbidden` when attempting
to access these endpoints.

#### Role and farm assignments

Permissions are represented as individual role and farm
assignments, rather than one global role per user.

The following rules apply:

- An active account must have at least one permission.
- An admin has exactly one global admin assignment with
  `farm_id: null` and no farm-scoped permissions.
- A manager must have at least one assigned farm.
- An operator must have exactly one farm for the operator role.
- A user may be a manager on one or more farms and an operator
  on a different farm.
- A user may have only one active permission per assigned farm.
- Assigned roles and farms must exist and must not be deleted.

The API validates these rules before writing any changes.
Invalid assignments receive `422 Unprocessable Content`.

#### Creating a user

Example request to `POST /v1/users`:

```json
{
  "email": "new.user@example.com",
  "full_name": "New User",
  "password": "GreenAnalytics2026!",
  "permissions": [
    {
      "role": "manager",
      "farm_id": 1
    },
    {
      "role": "operator",
      "farm_id": 2
    }
  ]
}
```

Farm IDs must refer to existing active farms.

New passwords must contain between 15 and 128 characters.
Long passphrases and Unicode characters are supported.
No uppercase, lowercase, digit or special character composition
rules are enforced, in accordance with the OWASP Authentication
Cheat Sheet guidance.

Password whitespace is preserved.

Passwords are hashed using the same Argon2id implementation
as the seed step. Neither passwords nor password hashes are
included in user responses.

The new password policy does not change existing seeded passwords.

#### Email identity

Email addresses are case-insensitive for login and user creation.

Email normalization is shared by the seed step, authentication
and user creation.

The database enforces normalized email storage through
`ck_users_email_normalized`. The existing UNIQUE constraint
enforces uniqueness of normalized addresses.

Duplicate email addresses receive `409 Conflict`, including
addresses belonging to deactivated users.

#### Changing permissions

Example request to `PATCH /v1/users/{id}`:

```json
{
  "permissions": [
    {
      "role": "manager",
      "farm_id": 1
    },
    {
      "role": "operator",
      "farm_id": 2
    },
    {
      "role": "manager",
      "farm_id": 3
    }
  ]
}
```

The request contains the complete desired permission set.

Unchanged assignments remain active. Removed assignments are
soft-deleted and newly assigned permissions are created.

The changes are transactional, so a failed update cannot leave
a partially updated permission set.

Permission changes take effect on the user's next protected
request, including requests using previously issued tokens.

User lists load the permission grants of the entire page in one
repository query rather than issuing a separate permission query
for every user.

#### Deactivating an account

Deactivation sets `is_deleted` on the user and their active
permissions. No additional account status flag is used.

A deactivated user:

- Cannot log in.
- Cannot use a previously issued access token.
- Is excluded from user lists.
- Receives `404 Not Found` when requested by ID.
- Retains their reserved email address.

Deactivated accounts are not automatically recreated or
reactivated by the user creation endpoint.

#### Reactivating an account

Admins can reactivate a deactivated account through
`POST /v1/users/reactivate`.

The endpoint accepts the same request body as user creation:
email, full name, password and permissions.

Reactivation:

- Preserves the existing user ID and email address.
- Preserves the original creation timestamp.
- Sets `is_deleted` to false.
- Hashes the supplied password using the shared Argon2id implementation.
- Validates and creates the requested permissions.
- Keeps historical permission rows soft-deleted.
- Runs in a single transaction.

An unknown email returns `404 Not Found`. An already active
account returns `409 Conflict`. Invalid input or assignments
return `422 Unprocessable Content`.

Previously issued tokens remain invalid after reactivation
because they are bound to the previous password hash.
Even if the same password is supplied again, Argon2 creates
a new salted hash.

Ordinary role and farm assignment changes do not invalidate
existing tokens.

Tokens issued before credential binding was introduced are
rejected and users must log in again.

Reactivation requires no additional database columns,
tables or indexes.

#### Protecting the last administrator

An admin may deactivate their own account or remove their own
admin role only if another active admin remains.

An operation that would leave the system without an active
admin receives `409 Conflict`.

Administrative mutations use transactions and a shared database
row lock to serialize changes. The caller's admin permission is
checked again after acquiring the lock.

### Harvests

A harvest has two times:

- `harvested_at` is when the crop was harvested. The client sends it, and it can't be later than the moment the harvest is recorded, so a time in the future is rejected with 422.
- `created_at` is when the harvest was recorded in the API. The API sets it.

Harvests stay as history when their farm, crop or quality grade is deleted. They are still listed and returned, and the response marks that farm, crop or grade with `"deleted": true`. A new harvest must point to active references. Any reference changed by an update must also point to an active resource.

`sort` takes `harvested_at`, `weight_kg` or `created_at`, with a leading `-` for descending. The default is `-harvested_at`, newest first. Harvests with the same value are ordered by `id` in the same direction, so pages never overlap.

The list is backed by two partial indexes in `services/postgres/db/init/04_create_indexes.sql`, `(harvested_at DESC, id DESC)` and `(weight_kg DESC, id DESC)`, both `WHERE is_deleted IS false`. They match the order and the deleted-row condition that the API sends, so the first page is read straight from the index instead of sorting the whole table. With about 50,000 harvests every list request answers in under 50 ms. The condition is written as `IS false` because that is what SQLAlchemy sends, and Postgres uses a partial index only when the query's condition matches it.

## Bruno

`api/bruno/` holds a Bruno collection. Open it in Bruno, choose the `local` environment and run a folder. Update the matching `.bru` file whenever an endpoint changes. The `auth` folder runs first: `Log in` saves the token, and every other request sends it through the collection's Bearer auth.

### Testing user management

Log in as the seeded admin before running the `users/` folder.

The folder covers:

1. Creating, listing and retrieving users.
2. Rejecting duplicate emails and invalid farm assignments.
3. Updating user permissions.
4. Logging in as the managed user.
5. Deactivating the user.
6. Rejecting the deleted user's token and reserved email reuse.
7. Reactivating the account with new credentials and assignments.
8. Rejecting the previously issued token and previous password.
9. Logging in with the replacement password.
10. Verifying the new farm scope.
11. Deactivating the test account after the sequence.

The collection keeps the admin token separate from the managed
user's old and new tokens.

The create request generates a unique email address and stores
the created user ID for subsequent requests.

The examples use farms 1, 2 and 3 from the local seed data.
These farms must be active.

Test accounts are soft-deleted after the sequence and their
email addresses remain reserved.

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

The tests never need a running PostgreSQL server. Integration tests also exercise actual repositories against isolated SQLite databases. In a test, FastAPI's `dependency_overrides` replace the data-access layer with a fake, so routers and services are tested on their own. The `client` fixture in `tests/conftest.py` clears every override and the cached settings after each test, so no test depends on state another one left behind. Most endpoint tests run as a signed-in admin stand-in. `test_auth_endpoints.py` removes it to check the real token check, and `test_seed.py` runs the seed step against SQLite. `test_authorization_endpoints.py` exercises real JWT login, the complete permission matrix and farm scoping through the actual repositories using an isolated SQLite database.

User management tests include:

- `test_user_permissions.py`: role and farm assignment rules.
- `test_user_schemas.py`: request validation and response safety.
- `test_user_service.py`: business rules and account lifecycle.
- `test_user_repository.py`: database queries and persistence.
- `test_user_endpoints.py`: HTTP behavior, authorization, existing
  token behavior and batched permission queries.

The Bruno collection exercises the running PostgreSQL-backed API.

SQLite tests do not verify PostgreSQL-specific row locking behavior.

## Coverage

`uv run pytest` measures coverage and fails below 90%. The threshold is set once in `pyproject.toml`, so local runs and CI apply the same rule. The report in the terminal lists the lines that no test runs.

`api/data_access/` and `api/db.py` are left out of the coverage figure. They are the only code that talks to SQLAlchemy, and a unit test without a database can't show that a SQL query is right. Business logic is kept out of them, so leaving them out hides nothing that matters. Repository queries are tested using isolated SQLite databases in `tests/test_user_repository.py`, `tests/test_farm_sensor_repository.py`, `tests/test_harvest_repository.py` and `tests/test_authorization_endpoints.py`. The tests in `api/tests/` are left out too, since they are part of the `api` package but are not application code.

## CI

Every pull request to `main` runs the `test` job in `.github/workflows/lint.yaml`. It fails when a test fails or coverage drops below 90%.
