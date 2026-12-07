# Data model

The schema contains 13 tables: 7 lookup tables, 5 entity tables, and 1 assignment table. The source is `data_model.dbml` and the image is `data_model.png`.

## Conventions

Every table has `created_at` and `updated_at` (`bigint` epoch seconds, UTC, as on the rest of the platform) and `is_deleted` (default `false`). Rows are only flagged and never removed, so the next module's pipelines, which find changes through `updated_at`, can also see deletions.

Every table has a surrogate `id`, because names and emails can change. Lookups use `integer` since they hold a handful of rows and the other tables use `bigint`. A foreign key has the same type as the id it points to.

All columns are `NOT NULL`.

Unique rules apply to active rows only (a unique index `WHERE is_deleted = false`). A plain unique would also count deleted rows, so a deleted farm name, email or serial could never be used again.

## Lookup tables

`reference_values.csv` mixes six kinds of value, so each kind has its own table: `roles`, `quality_grades`, `sensor_types`, `infrastructure_types`, `growing_system_types` and `crop_categories`. Each table has a unique `name` and a `description`. `sensor_types` also has `unit`, `normal_min` and `normal_max`.

`cities` comes from `farm_export.csv` and has one row per distinct `name`, `region` and `country`, unique as a combination. It stores each city once, so spelling variants cannot appear. The export has 75 farms in 7 cities.

## Relationships

Most relationships are one-to-many (roles → users, cities → farms, crop categories → crops, sensor types → sensors, and similar). Users and farms have a many-to-many relationship through user_farms. Farms can have multiple sensors and harvests, and crops can appear in multiple harvests.

## Entity tables

**users** has `email`, `full_name`, `role_id` and `password_hash`. The plain-text password is never stored.

**farms** has `name`, `street_address`, `city_id`, `latitude`, `longitude`, `infrastructure_type_id`, `growing_system_type_id`, `floor_area_sq_m` and `growing_beds`. Checks keep coordinates in range and area and beds above 0.

**crops** has `name`, `crop_category_id` and `description`.

**sensors** has `serial_number`, `farm_id` and `sensor_type_id`. A farm's sensor types are not unique. Each farm has one of each today, but the business never required it.

**harvests** has `farm_id`, `crop_id`, `quality_grade_id`, `weight_kg`, `harvested_at`. The export's `logged_at` is stored as `created_at`.

## Assignment table

**user_farms** links users to farms, with a unique `(user_id, farm_id)` pair. Admins have no rows, operators have one and managers have several, so every role is queried the same way. A table constraint cannot check the admin and operator rules across tables, so a database trigger or the API enforces them.
