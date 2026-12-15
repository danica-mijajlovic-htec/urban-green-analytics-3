# API

The API is how people and other systems work with Urban Green's operational data. It is built with FastAPI, talks to PostgreSQL through SQLAlchemy and is tested with pytest.

It provides CRUD operations for farms, sensors and crops, along with read-only access to reference data.

## Structure

```text
api/
├── main.py            # application setup and router registration
├── config.py          # environment-based settings
├── db.py              # SQLAlchemy engine and session management
├── errors.py          # application errors and error codes
├── error_handlers.py  # centralized HTTP error handling
├── routers/           # HTTP endpoints and versioned routing
├── services/          # business logic and repository protocols
├── data_access/       # repositories and database operations
│   └── models/        # SQLAlchemy ORM models
├── schemas/           # Pydantic request and response models
├── tests/             # unit, HTTP and integration tests
├── Dockerfile
└── bruno/             # versioned API collection
```

A request goes router → service → data access.

Routers handle HTTP requests and responses, services implement business rules, and repositories communicate with the database.

Services depend on protocols rather than concrete repository classes, allowing them to be tested independently of SQLAlchemy.

Each request gets its own database session. Write operations commit their changes on success, and failed database operations are rolled back.

The code is the `api` package, so modules are imported as `from api.config import ...` from the repository root, with no extra path settings.

The database schema belongs to the initialization scripts in `services/postgres/`. The API never creates or alters tables.

## Settings

Settings come from environment variables documented in `.env.example`.

| Variable | Meaning |
|---|---|
| `API_DATABASE_URL` | SQLAlchemy connection URL for the operational database |
| `API_PORT` | Host port exposed by Docker Compose. Default: 8000. |

Example database URL inside Docker:

```text
postgresql+psycopg://user:password@postgres-operational-db:5432/urban_green
```

Settings are checked when the application starts. Without `API_DATABASE_URL`, startup fails with a validation error naming the missing setting.

Do not commit credentials or the local `.env` file.

## Run

### With Docker Compose

From the repository root:

```bash
docker compose up -d --build --wait fastapi-operational-api
docker compose ps
```

The API starts only after `postgres-operational-db` becomes healthy. It has its own health check, so both services should report a healthy status.

- Health: http://localhost:8000/health
- Interactive documentation: http://localhost:8000/docs
- OpenAPI schema: http://localhost:8000/openapi.json

View API logs:

```bash
docker compose logs fastapi-operational-api
```

### Locally, outside Docker

PostgreSQL must be running. Outside Docker, the database is reached through localhost and the configured host port, rather than the Docker service name.

If the API container is running, stop it first to avoid a port conflict:

```bash
docker compose stop fastapi-operational-api
```

Run the API from the repository root:

```bash
API_DATABASE_URL="postgresql+psycopg://<user>:<password>@localhost:<POSTGRES_PORT>/<database>" uv run --locked fastapi dev api/main.py
```

Alternatively, use a different API port with `--port 8001`.

## Health endpoint

`GET /health` runs `SELECT 1` against the database.

| Database | Status | Body |
|---|---|---|
| reachable | 200 | `{"status": "ok", "database": "reachable"}` |
| unreachable | 503 | `{"status": "unavailable", "database": "unreachable"}` |

Database connection attempts have a three-second connection timeout. When the check fails, the reason is logged.

The health endpoint is not versioned.

## API versioning

All operational endpoints are exposed under `/v1`.

Versioned routers are registered centrally in `routers/v1.py`.

Authentication and authorization are outside the scope of the current implementation.

## Endpoints

### Reference data

Reference data is read-only.

| Method | Endpoint | Description |
|---|---|---|
| GET | `/v1/cities` | List cities |
| GET | `/v1/infrastructure-types` | List infrastructure types |
| GET | `/v1/growing-system-types` | List growing system types |
| GET | `/v1/sensor-types` | List sensor types |
| GET | `/v1/crop-categories` | List crop categories |

All reference endpoints support pagination and return active records only.

### Farms

| Method | Endpoint | Description | Success status |
|---|---|---|---|
| GET | `/v1/farms` | List farms | 200 |
| GET | `/v1/farms/{farm_id}` | Get a farm by ID | 200 |
| POST | `/v1/farms` | Create a farm | 201 |
| PATCH | `/v1/farms/{farm_id}` | Update a farm | 200 |
| DELETE | `/v1/farms/{farm_id}` | Soft-delete a farm | 204 |

Farm responses include related city, infrastructure type and growing system type information.

Example request body for creating a farm:

```json
{
  "name": "Example Farm",
  "street_address": "Main Street 15",
  "city_id": 1,
  "latitude": "52.520000",
  "longitude": "13.405000",
  "infrastructure_type_id": 1,
  "growing_system_type_id": 1,
  "floor_area_sq_m": 200,
  "growing_beds": 40
}
```

Example partial update:

```json
{
  "growing_beds": 50
}
```

### Sensors

| Method | Endpoint | Description | Success status |
|---|---|---|---|
| GET | `/v1/sensors` | List sensors | 200 |
| GET | `/v1/sensors/{sensor_id}` | Get a sensor by ID | 200 |
| POST | `/v1/sensors` | Create a sensor | 201 |
| PATCH | `/v1/sensors/{sensor_id}` | Update a sensor | 200 |
| DELETE | `/v1/sensors/{sensor_id}` | Soft-delete a sensor | 204 |

Sensor responses include sensor type information and basic information about the associated farm.

Example request body for creating a sensor:

```json
{
  "farm_id": 1,
  "sensor_type_id": 1,
  "serial_number": "EXAMPLE-SENSOR-001"
}
```

Example partial update:

```json
{
  "serial_number": "EXAMPLE-SENSOR-002"
}
```

The `farm_id` field cannot be changed after creation.

### Crops

| Method | Endpoint | Description | Success status |
|---|---|---|---|
| GET | `/v1/crops` | List crops | 200 |
| GET | `/v1/crops/{crop_id}` | Get a crop by ID | 200 |
| POST | `/v1/crops` | Create a crop | 201 |
| PATCH | `/v1/crops/{crop_id}` | Update a crop | 200 |
| DELETE | `/v1/crops/{crop_id}` | Soft-delete a crop | 204 |

Crop responses include the associated crop category.

Example request body for creating a crop:

```json
{
  "name": "Example Crop",
  "crop_category_id": 1,
  "description": "A crop created for demonstration purposes."
}
```

Example partial update:

```json
{
  "description": "Updated crop description."
}
```

## Pagination and filtering

All list endpoints support limit-offset pagination.

| Parameter | Default | Validation |
|---|---|---|
| `limit` | 20 | Integer between 1 and 100 |
| `offset` | 0 | Non-negative integer |

Paginated responses contain:

- `items`: resources on the requested page.
- `total`: total number of active resources matching the filters.
- `limit`: requested page size.
- `offset`: number of skipped matching resources.

Example response structure:

```json
{
  "items": [],
  "total": 0,
  "limit": 20,
  "offset": 0
}
```

Results are ordered by ID to provide consistent pagination.

The supported resource filters are:

| Resource | Filters |
|---|---|
| Farms | `name`, `city_id`, `infrastructure_type_id`, `growing_system_type_id` |
| Sensors | `farm_id`, `sensor_type_id`, `serial_number` |
| Crops | `name`, `crop_category_id` |

Name and serial number filters use case-insensitive substring matching. Multiple filters are combined using AND.

Example requests:

```bash
curl "http://localhost:8000/v1/farms?limit=5&offset=0"

curl "http://localhost:8000/v1/farms?city_id=1"

curl "http://localhost:8000/v1/farms?name=Urban"

curl "http://localhost:8000/v1/sensors?farm_id=1&sensor_type_id=1"

curl "http://localhost:8000/v1/crops?crop_category_id=1"
```

An empty page returns HTTP 200 with an empty `items` array.

The `total` field represents all matching active records, not just the number of records returned on the current page.

## Request validation

Pydantic schemas validate incoming request data before business logic is executed.

Separate schemas are used for creation, partial updates and responses.

Validation includes:

- Required fields and non-empty strings.
- String lengths matching database limits.
- Positive resource identifiers.
- Positive farm floor area and growing bed count.
- Latitude between -90 and 90.
- Longitude between -180 and 180.
- Valid pagination parameters.
- Rejection of unknown request fields.
- Rejection of explicit null values in PATCH requests.
- Rejection of empty PATCH requests.

PATCH updates only the fields provided by the client.

Identifiers and audit fields are managed by the server and cannot be assigned through create or update requests.

Successful POST requests return HTTP 201 and a `Location` header generated from the corresponding GET route.

Successful DELETE requests return HTTP 204 without a response body.

## Business rules

### Farms

- Farm names must be unique.
- City, infrastructure type and growing system type references must point to active resources.
- Floor area and growing bed count must be positive.
- A farm cannot be deleted while active sensors or active user permissions reference it.
- Existing historical harvest records are retained.

### Sensors

- Sensor serial numbers must be unique.
- Sensors can only be created in active farms.
- Sensor type references must point to active sensor types.
- A sensor's farm cannot be changed after creation.
- Sensor deletion does not remove historical measurements.

Sensor creation locks the associated farm row within the transaction. Farm deletion also locks the farm row before checking active dependencies. This protects against concurrent sensor creation and farm deletion through the API.

### Crops

- Crop names must be unique.
- Crop category references must point to active categories.
- A crop cannot be deleted while active harvest records reference it.

Resource deletion that violates dependency rules returns HTTP 409 with the `RESOURCE_IN_USE` error code.

## Soft deletion

DELETE operations use soft deletion rather than physically removing database rows.

The `is_deleted` flag is set to true and the modification timestamp is updated.

The SQLAlchemy session applies default soft-delete filtering to ORM queries, including lists, individual resource lookups, counts and reference validation.

Deleted resources:

- Are excluded from regular API responses and list totals.
- Return HTTP 404 when accessed by ID.
- Cannot be updated or deleted again through the API.
- Cannot be used as new active references.
- Continue to occupy their unique names or serial numbers.

Uniqueness constraints apply to both active and deleted records.

Internal ORM queries can explicitly include deleted records using the `include_deleted` execution option.

For example:

```python
statement = select(Farm).execution_options(include_deleted=True)
```

Raw SQL queries must apply soft-delete conditions explicitly.

The current API does not expose restore or hard-delete operations.

## Audit fields

The server manages the following fields:

| Field | Meaning |
|---|---|
| `id` | Database-generated identifier |
| `created_at` | Creation timestamp in Unix epoch seconds |
| `updated_at` | Modification timestamp in Unix epoch seconds |
| `is_deleted` | Internal soft-delete flag |

On creation, `created_at` and `updated_at` have the same value.

Updates and soft deletions preserve `created_at` and advance `updated_at`.

To keep modification timestamps strictly increasing when multiple writes occur within the same second, the new timestamp is calculated as:

```python
max(current_timestamp, previous_updated_at + 1)
```

As a result, rapid consecutive updates may temporarily advance `updated_at` beyond the current wall-clock time.

Clients cannot modify audit fields directly.

## Error handling

Operational endpoints use a consistent error response format.

Example:

```json
{
  "error": {
    "code": "RESOURCE_NOT_FOUND",
    "message": "Farm was not found.",
    "details": []
  }
}
```

The supported application error codes are:

| HTTP status | Error code | Meaning |
|---|---|---|
| 404 | `RESOURCE_NOT_FOUND` | Resource is missing or deleted |
| 409 | `DUPLICATE_RESOURCE` | Unique value is already in use |
| 409 | `RESOURCE_IN_USE` | Active dependencies prevent deletion |
| 422 | `INVALID_REFERENCE` | Reference is missing or deleted |
| 422 | `VALIDATION_ERROR` | Request or data validation failed |
| 503 | `DATABASE_UNAVAILABLE` | Database connection is unavailable |
| 500 | `INTERNAL_ERROR` | Unexpected application failure |

Framework-level HTTP errors use the `HTTP_ERROR` code.

Request validation errors include field-level details where available.

Database integrity errors are classified using PostgreSQL SQLSTATE codes:

| SQLSTATE | Database error | HTTP status |
|---|---|---|
| `23505` | Unique constraint violation | 409 |
| `23503` | Foreign key constraint violation | 422 |
| `23514` | Check constraint violation | 422 |

Failed database operations are rolled back.

Unexpected database errors are not exposed directly to clients.

The health endpoint retains its dedicated health response format.

## Bruno collection

The versioned Bruno collection is located in `api/bruno/`.

It contains 21 HTTP requests:

| Group | Requests |
|---|---|
| Health | 1 |
| Reference data | 5 |
| Farms | 5 |
| Sensors | 5 |
| Crops | 5 |

The collection also includes a Local environment and automated response assertions.

### Running the collection

1. Start PostgreSQL and the API using Docker Compose.
2. Open the `api/bruno/` directory in Bruno using Open Collection.
3. Select the Local environment.
4. Send the Health request to verify connectivity.
5. Run the entire collection through the Collection Runner.

The Local environment uses `http://localhost:8000` by default.

If the API port differs from the default, update the `baseUrl` environment variable.

### CRUD workflows

Each CRUD workflow follows this order:

```text
List → Create → Get → Update → Delete
```

Create requests generate unique test values and store the returned resource ID in a runtime variable.

Subsequent requests use that ID instead of modifying existing seed resources.

When running requests individually, execute the corresponding Create request before Get, Update or Delete.

The collection verifies:

- Expected HTTP status codes.
- Pagination response structure.
- Resource identifiers.
- Creation timestamps.
- Location headers.
- Resource identity across CRUD requests.

Run CRUD workflows only against a local development or dedicated test database.

Soft-deleted test rows remain in the database, and interrupted workflows may leave active test resources.

## Tests

### Unit and HTTP tests

From the repository root:

```bash
uv run --locked pytest
```

FastAPI dependency overrides replace repositories with test doubles, allowing routers and services to be tested independently of a running database.

Tests cover:

- Successful CRUD operations.
- Request validation failures.
- Missing resources.
- Duplicate resources.
- Invalid references.
- Resource deletion restrictions.
- Pagination and filtering parameters.
- Standardized error responses.
- Location headers.
- API versioning.

When `TEST_DATABASE_URL` is not configured, PostgreSQL integration tests are skipped.

### PostgreSQL integration tests

Integration tests use real SQLAlchemy repositories and a running, initialized PostgreSQL database.

Start the local database if needed:

```bash
docker compose up -d --build --wait postgres-operational-db
```

Set `TEST_DATABASE_URL` to the local operational database URL and run pytest:

```bash
TEST_DATABASE_URL="$(uv run --locked --env-file .env python -c 'from api.config import get_settings; from sqlalchemy.engine import make_url; print(make_url(str(get_settings().database_url)).set(host="127.0.0.1", port=5432).render_as_string(hide_password=False))')" \
uv run --locked pytest
```

This example assumes PostgreSQL is exposed on host port 5432. Adjust the port if your local configuration differs.

Integration tests verify real database behavior, including:

- Farm, sensor and crop CRUD persistence.
- Default soft-delete filtering.
- Exclusion of deleted resources from list totals.
- Active reference validation.
- Uniqueness constraints.
- Audit timestamp behavior.
- Resource dependency checks.
- Explicit access to deleted records through internal ORM queries.

CRUD integration tests use an outer transaction and savepoints to roll back test changes even when repository methods commit.

PostgreSQL identity sequences may still advance during tests.

Never point integration tests at a production database.

## Coverage

Pytest measures coverage and fails below 90%, as configured in `pyproject.toml`.

The configured coverage scope excludes:

- `api/data_access/`
- `api/db.py`
- `api/tests/`

The reported coverage therefore measures the included application modules, rather than the entire database access implementation.

Database queries and persistence behavior are additionally verified using PostgreSQL integration tests.

## Code quality

Run the following checks before submitting a pull request:

```bash
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pytest
```

Also run the PostgreSQL integration tests and the Bruno collection against the local environment.

## CI

Every pull request to `main` runs the lint and test jobsin `.github/workflows/lint.yaml`.
The lint job checks Ruff linting and formatting. The test job starts an initialized PostgreSQL database
using Docker Compose and runs both unit and integration tests with coverage.

The job fails when a test fails or coverage drops below 90%. Database logs are collected on failure, and temporary
containers and volumes are removed after the test run.