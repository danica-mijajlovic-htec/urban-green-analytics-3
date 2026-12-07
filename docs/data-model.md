# Data model

Entity relationship diagram

The DBML source of the diagram is data-model.dbml. Edit it on dbdiagram.io and export a new image when the model changes.

This document describes the relational model for the farm platform. It covers what each table is for, how the export files map onto it, and the decisions behind it. The tables themselves are created in the next ticket.

## Conventions

These rules apply to every table.

- Primary keys. Every table has a surrogate id integer primary key. Natural values from the export (farm names, emails, serial numbers) are never used as keys, because they can change and, with soft delete, can repeat.
- Timestamps. Every timestamp is a bigint holding seconds since the Unix epoch, in UTC. This is the platform convention, and the same representation is used later in Spark and ClickHouse, which avoids time zone bugs between systems. Values like 2020-01-01T05:00:00Z in the export are converted on import.
- Audit columns. Every table, lookup and assignment tables included, has:
created_at bigint not null: when the row was created
updated_at bigint not null: when the row last changed, including when it was marked as deleted
is_deleted boolean not null default false
- Soft delete. Rows are never removed with DELETE. A delete sets is_deleted = true and updates updated_at. The next module's pipelines pick up only rows changed since their last run, and a physically deleted row would never reach them.
- Foreign keys. Every reference is a not null foreign key unless stated otherwise. Historical rows keep pointing at soft-deleted parents, so history stays intact.
- Numbers. Measured quantities use decimal with an explicit precision, never floating point, to avoid rounding errors.

## Tables

| Table | Purpose |
|---|---|
| `users` | People who sign in to the platform: email, full name, role and password hash. |
| `roles` | Lookup: the three roles (`admin`, `manager`, `operator`) with their descriptions. |
| `user_farms` | Assignment table. One row means "this user has access to this farm". |
| `farms` | The farms: name, street address, coordinates, size, number of growing beds, infrastructure and growing system. |
| `cities` | The cities farms are located in, with their region and country. |
| `infrastructure_types` | Lookup: type of facility, e.g. `Hydroponic Facility`, `Aeroponic Facility`. |
| `growing_system_types` | Lookup: growing method, e.g. `Vertical Farming`, `Tower Farming`, `Flat Bed Farming`. |
| `sensors` | Physical sensors installed on a farm, identified by serial number. |
| `sensor_types` | Lookup: what a sensor measures, with its unit and normal range. |
| `crops` | The crops grown on the farms, with their category and description. |
| `crop_categories` | Lookup: e.g. `Leafy Greens`, `Herbs`, `Microgreens`, `Specialty Crops`. |
| `harvests` | The harvest log: which farm harvested how many kilograms of which crop, in which quality grade, and when. |
| `quality_grades` | Lookup: quality grades from `Grade A - Premium` to `Grade E - Livestock Feed`. |

## Mapping from the export files

Most export columns map directly to a column of the same or a similar name. The exceptions:

| Export column | Model |
|---|---|
| `users.role` | `users.role_id` → `roles.id` |
| `users.assigned_farms` | one row per farm in `user_farms` |
| `users.initial_password` | **not stored**, hashed on import into `users.password_hash` |
| `farms.city`, `region`, `country` | `cities` (via `farms.city_id`) |
| `farms.infrastructure_type` | `farms.infrastructure_type_id` → `infrastructure_types.id` |
| `farms.growing_system_type` | `farms.growing_system_type_id` → `growing_system_types.id` |
| `sensors.farm_name`, `harvest.farm_name` | `farm_id` → `farms.id` |
| `sensors.sensor_type` | `sensors.sensor_type_id` → `sensor_types.id` |
| `crops.crop_category` | `crops.category_id` → `crop_categories.id` |
| `harvest.crop_name` | `harvests.crop_id` → `crops.id` |
| `harvest.quality_grade` | `harvests.quality_grade_id` → `quality_grades.id` |
| `harvest.logged_at` | `harvests.created_at` |
| `reference_values.csv` | split into six lookup tables by `reference_type` |

Prices and tariffs in `data/economics/` are not part of this model.

## Decisions

| # | Topic | Decision | Why | Rejected alternatives |
|---|---|---|---|---|
| 1 | Users and farms | One assignment table `user_farms`, one row per user and farm. Admin has 0 rows, operator 1, manager several. | All three roles work the same way, so no special cases leak into queries. | `farm_id` in `users` (no managers with several farms); `farm_id` for operators plus a table for managers (two places for the same fact); a list of farms in one column (breaks 1NF). |
| 2 | Key of `user_farms` | Surrogate `id` plus unique `(user_id, farm_id)` among rows that are not deleted. | A soft-deleted assignment stays in the table, so a farm could not be assigned to the same user again with a composite primary key. | Composite primary key `(user_id, farm_id)`. |
| 3 | `reference_values.csv` | Split into six lookup tables, one per `reference_type`. | Foreign keys guarantee the right kind of value. Only sensor types have `unit`, `normal_min` and `normal_max`. | One generic `reference` table (a farm could get a crop category as its infrastructure type, and 17 of 24 rows would have empty columns). |
| 4 | Roles | Lookup table `roles`. | The database rejects roles that do not exist, the description is kept, and a new role is a new row. | `varchar` with a `CHECK` constraint, or a Postgres `ENUM` (schema change to add a role, no description, no soft delete). |
| 5 | Cities | Table `cities` with name, region and country. Street address stays in `farms`. | Region and country depend on the city, not the farm (3NF). Seven cities, one country. | Text columns in `farms` (repeated data, inconsistent spelling); separate `countries`, `regions` and `cities` tables (too much for one country). |
| 6 | Unique and soft delete | `users.email`, `farms.name`, `sensors.serial_number` and `user_farms (user_id, farm_id)` are unique only where `is_deleted = false`. Lookup tables, `crops.name` and `cities` use a plain unique constraint. | Business values must be reusable after a delete (returning user, new farm with an old name, reinstalled sensor). A deleted lookup value is restored instead of duplicated, so old rows keep the same id. | Plain unique everywhere (deleted values blocked forever); partial unique everywhere (duplicate lookup values). |
| 7 | Harvest timestamps | `harvested_at` keeps the harvest time, `logged_at` is stored as `created_at`. No unique constraint besides `id`. | `logged_at` is the moment the row was created. The same farm can harvest the same crop several times a day. | A separate `logged_at` column (duplicates `created_at`). |
| 8 | Password | `initial_password` is not stored, only `password_hash`. | Plain-text passwords must never be stored. | Storing the password as text. |
| 9 | Timestamps | `bigint` seconds since the Unix epoch, in UTC. | Platform convention, same in Spark and ClickHouse, no time zone bugs. | `timestamp` / `timestamptz`. |
| 10 | Soft delete | `is_deleted` flag, no `DELETE`, no `ON DELETE CASCADE`. | Pipelines read only changed rows via `updated_at`, and a deleted row would never reach them. History stays intact. | Physical delete; moving deleted rows to an archive table. |
| 11 | Numbers and checks | `decimal(9,6)` for coordinates, `decimal(10,2)` for weight and sensor ranges, `integer` for area and beds. Check constraints: `latitude` between -90 and 90, `longitude` between -180 and 180, `weight_kg > 0`, `floor_area_sq_m > 0`, `growing_beds >= 0`, `normal_min <= normal_max`, `harvested_at <= created_at`. | Exact values without floating-point rounding, with room for values like pH 5.5. The database refuses values that cannot be true (a negative weight, impossible coordinates, an inverted normal range, a harvest logged before it was harvested) instead of relying on the application. | `float` / `double`; validation only in the application. |
| 12 | Economics | Prices and tariffs from `data/economics/` are not in the model. | They do not go into Postgres and come back in a later module. | – |

DBML cannot express partial indexes, so the condition `WHERE is_deleted = false` is recorded as a note on the column.
