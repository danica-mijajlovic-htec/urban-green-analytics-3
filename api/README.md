# API

The API is how people and other systems work with Urban Green's operational data. It is built with FastAPI, talks to Postgres through SQLAlchemy and is tested with pytest.

## Structure

```
api/
├── main.py              # creates the app, checks settings at startup, includes the routers
├── config.py            # settings from environment variables starting with API_
├── db.py                # SQLAlchemy engine and one session per request
├── models.py            # SQLAlchemy ORM models
├── routers/             # HTTP: paths, status codes, request and response handling
├── services/            # logic, independent of HTTP and of SQLAlchemy
├── data_access/         # the only code that runs SQL queries
├── schemas/             # Pydantic models for request and response bodies
├── tests/               # unit, endpoint and repository tests
│   ├── conftest.py      # shared fixtures and clean state after each test
│   ├── test_config.py   # settings and the startup check
│   └── test_health.py   # /health with the database reachable and unreachable
├── Dockerfile
└── bruno/               # Bruno collection for calling the API by hand
```

A request goes router → service → data access. Routers deal with HTTP, services hold the logic, and data access is a thin layer that only talks to the database. Services depend on a protocol rather than on the data-access classes, so a test can hand them a fake.

The code is the `api` package, so modules are imported as `from api.config import …` from the repository root, with no extra path settings.

The schema belongs to the init scripts in `services/postgres/`. The API never creates or alters tables.

## Settings

All application settings come from environment variables that start with `API_`. They are documented in `.env.example`.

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

Postgres has to be running. Run the following command from the repository root.

If the API container is running too, stop it first (`docker compose stop fastapi-operational-api`) or add `--port 8001`, because both use port 8000.

Outside Docker the database is reached through `localhost` and `POSTGRES_PORT`, not through the service name:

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

All resource endpoints use the `/v1` prefix.

Interactive docs: http://localhost:8000/docs

### Conventions

- **Lists** return `{"items", "total", "limit", "offset"}`. `limit` defaults to 50 (maximum 100).
- **Filters**: farms by `city_id`, `infrastructure_type_id`, `growing_system_type_id`, `name`; sensors by `farm_id`, `sensor_type_id`; crops by `category_id`, `name`; harvests by `farm_id`, `crop_id`, `quality_grade_id`, `harvested_from`, `harvested_to`.
- **Errors** always look like `{"error": {"code", "message", "details"}}`: 404 missing, 409 duplicate name or serial number, 422 invalid input or unknown reference.
- **Updates** are `PATCH` and change only the fields sent. A sensor's farm cannot be changed.
- **Deleting** marks `is_deleted` and keeps the row. Deleted rows are hidden from ORM queries by default (`data_access/soft_delete.py`). Deleting a farm also deletes its sensors. The names and serial numbers of deleted rows stay reserved.
- **Timestamps** use integer Unix epoch seconds in UTC, not milliseconds or formatted date strings. `created_at` and `updated_at` are set by the API. `harvested_at` is supplied by the client.

### Harvest logs

Harvest logs distinguish the actual harvest time (`harvested_at`) from the time the entry was recorded (`created_at`).

Yield reports should use `harvested_at`, since harvests may be recorded days after they happen.

Create and update requests accept:

- `farm_id`
- `crop_id`
- `quality_grade_id`
- `weight_kg`
- `harvested_at`

System-managed fields cannot be supplied by clients.

Creation time remains unchanged on update. Harvest time cannot be in the future or after the creation time. Weight must be positive and fit the database's `NUMERIC(10,2)` type.

#### Listing harvests

| Parameter | Meaning |
|---|---|
| `farm_id` | Filter by farm |
| `crop_id` | Filter by crop |
| `quality_grade_id` | Filter by quality grade |
| `harvested_from` | Inclusive lower time bound, UTC epoch seconds |
| `harvested_to` | Inclusive upper time bound, UTC epoch seconds |
| `sort_by` | `id`, `harvested_at`, `created_at` or `weight_kg` |
| `sort_order` | `asc` or `desc` |
| `limit` | Default 50, maximum 100 |
| `offset` | Number of matching rows to skip, default 0 |

Filters can be combined. The default ordering is `harvested_at DESC, id DESC`.

Non-ID sort fields use the ID as a deterministic tie-breaker in the same direction.

Example:

```bash
curl 'http://localhost:8000/v1/harvests?farm_id=35&harvested_from=1630680300&harvested_to=1736262000&limit=50'
```

#### Historical references and deletion

Deleted harvests are excluded from lookups, lists and total counts.

Active harvests remain readable after their farm, crop or quality grade is soft-deleted.

Harvest reads deliberately bypass the global soft-delete filter to allow historical references to be loaded, while explicitly excluding deleted harvests themselves.

New harvests and changed references must point to active resources.

The global soft-delete mechanism remains unchanged.

#### Pagination and performance

Offset pagination follows the existing API contract and supports direct page access. The total count includes all active rows matching the filters, independently of the page size.

Local measurements used 50,381 active seeded harvests, a page size of 50, three warm-up requests and twenty measured sequential HTTP requests per scenario.

Warm-up requests were excluded from the reported statistics.

| Scenario | Offset | Median | P95 | Max |
|---|---:|---:|---:|---:|
| Unfiltered first page | 0 | 57.83 ms | 63.23 ms | 63.47 ms |
| Unfiltered deep page | 40000 | 81.25 ms | 92.87 ms | 97.11 ms |
| Filtered first page | 0 | 6.15 ms | 7.42 ms | 8.04 ms |
| Filtered deep page | 473 | 7.52 ms | 9.90 ms | 10.47 ms |

The filtered scenarios used farm 35 and the inclusive harvest time range 1630680300 to 1736262000, matching 523 rows.

Actual repository-generated SQL statements were examined using `EXPLAIN (ANALYZE, BUFFERS)`.

| Scenario | COUNT execution | List execution |
|---|---:|---:|
| Unfiltered first page | 4.888 ms | 57.176 ms |
| Unfiltered deep page | 5.064 ms | 73.901 ms |
| Filtered first page | 0.372 ms | 1.083 ms |
| Filtered deep page | 0.395 ms | 1.166 ms |

The existing `idx_harvests_farm_id` index supports the measured filtered queries through a Bitmap Index Scan followed by a Bitmap Heap Scan.

No additional indexes were introduced because the measured response times satisfy the one-second requirement. Additional indexes would introduce storage and write overhead.

Deep unfiltered pages require more work and may use temporary disk space for sorting.

Keyset pagination and a partial composite index on active harvests ordered by harvest time and ID are possible future optimizations as the table grows. Their benefits should be measured before introducing them.

The total count is retained because its measured cost is small and it provides useful pagination metadata.

These measurements represent a warmed-up local workload, not a concurrent production load test.

## Bruno

`api/bruno/` holds a Bruno collection. Open it in Bruno, choose the `local` environment and run a folder. Update the matching `.bru` file whenever an endpoint changes.

The `harvests` folder includes:

- List harvests.
- List filtered harvests.
- Create harvest.
- Get harvest.
- Update harvest.
- Delete harvest.
- Get deleted harvest.

Run the requests in sequence so the ID returned by the create request is available to subsequent requests.

The final request verifies that a deleted harvest is no longer accessible and returns `404`.

The reference folder also includes the quality grades endpoint.

## Tests

From the repository root:

```bash
uv run pytest
```

The tests do not need a running database.

FastAPI's `dependency_overrides` replace the data-access layer with a fake for endpoint tests. Services are tested independently using fake stores.

The `client` fixture in `tests/conftest.py` clears overrides and cached settings after each test, so no test depends on state another one left behind.

### Harvest repository tests

Harvest repository tests exercise the actual `HarvestRepository` implementation using a mocked SQLAlchemy Session.

Unlike a fake repository that imitates filtering behavior, these tests call the real repository methods and inspect the SQLAlchemy statements passed to the session.

The statements are compiled using the PostgreSQL dialect without connecting to a database.

The tests verify:

- Individual and combined filters.
- Inclusive lower and upper harvest time boundaries.
- Ascending and descending ordering.
- Deterministic ID tie-breaking.
- Pagination through LIMIT and OFFSET.
- Consistent filters in list and count queries.
- Exclusion of soft-deleted harvests.
- Historical-reference joins and execution options.
- Active-reference checks.
- Repository interactions with the session during creation, updates and soft deletion.

These tests verify query construction and repository behavior without executing SQL against a running database.

Actual SQL execution and performance are checked separately against the seeded PostgreSQL database.

All repository tests run as part of the regular test suite without additional environment variables, database services or conditional skips.

To run only the harvest repository tests:

```bash
uv run --locked pytest api/tests/test_harvest_repository.py --no-cov -v
```

## Coverage

`uv run pytest` measures coverage and fails below 90%. The threshold is set once in `pyproject.toml`, so local runs and CI apply the same rule. The report in the terminal lists the lines that no test runs.

`api/data_access/` and `api/db.py` are left out of the existing coverage calculation. However, harvest repository query construction is explicitly verified by database-independent unit tests.

Actual query execution and performance are checked against the seeded database.

The tests in `api/tests/` are left out of the coverage calculation because they are not application code.

## CI

Every pull request to `main` runs the `test` job in `.github/workflows/lint.yaml`.

It fails when a test fails or coverage drops below 90%.

The harvest repository tests run within the existing test job without requiring a PostgreSQL service or additional environment variables.
