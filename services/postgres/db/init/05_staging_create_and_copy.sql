-- Stage 1 of the seed load: the export files go as they are into staging tables.
-- Every column is text, so COPY accepts the file exactly as it is.
-- Type conversion happens later, in the transformation (06-08).
-- The staging schema is dropped in 10_drop_staging.sql.

CREATE SCHEMA staging;

CREATE TABLE staging.reference_values (
    reference_type text,
    value          text,
    description    text,
    unit           text,
    normal_min     text,
    normal_max     text
);

CREATE TABLE staging.farms_export (
    farm_name           text,
    street_address      text,
    city                text,
    region              text,
    country             text,
    latitude            text,
    longitude           text,
    infrastructure_type text,
    growing_system_type text,
    floor_area_sq_m     text,
    growing_beds        text
);

CREATE TABLE staging.crops_export (
    crop_name     text,
    crop_category text,
    description   text
);

CREATE TABLE staging.sensors_export (
    farm_name     text,
    serial_number text,
    sensor_type   text
);

CREATE TABLE staging.harvests_export (
    farm_name     text,
    crop_name     text,
    quality_grade text,
    weight_kg     text,
    harvested_at  text,
    logged_at     text
);

COPY staging.reference_values FROM '/data/reference_values.csv'
    WITH (FORMAT csv, HEADER MATCH, ENCODING 'UTF8');

COPY staging.farms_export FROM '/data/farms_export.csv'
    WITH (FORMAT csv, HEADER MATCH, ENCODING 'UTF8');

COPY staging.crops_export FROM '/data/crops_export.csv'
    WITH (FORMAT csv, HEADER MATCH, ENCODING 'UTF8');

COPY staging.sensors_export FROM '/data/sensors_export.csv'
    WITH (FORMAT csv, HEADER MATCH, ENCODING 'UTF8');

COPY staging.harvests_export FROM '/data/harvests_export.csv'
    WITH (FORMAT csv, HEADER MATCH, ENCODING 'UTF8');

-- created_at/updated_at for rows from the old systems that have no timestamp of
-- their own: the first midnight (UTC) after the latest logged harvest in this
-- export. It is computed from the data, so it stays after every logged_at
-- whenever the export is regenerated. Computed once here, because
-- staging.migrated_at() is called for every loaded row.
CREATE TABLE staging.load_info AS
SELECT extract(
           epoch FROM date_trunc('day', max(logged_at::timestamptz), 'UTC')
                      + interval '24 hours'
       )::bigint AS migrated_at
FROM staging.harvests_export;

CREATE FUNCTION staging.migrated_at() RETURNS bigint
    LANGUAGE sql STABLE
    AS $$ SELECT migrated_at FROM staging.load_info $$;
