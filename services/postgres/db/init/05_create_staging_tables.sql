-- every column is text so COPY accepts the files as they are,
-- types are converted in script 07

CREATE TABLE staging_reference_values (
    reference_type   TEXT,
    value            TEXT,
    description      TEXT,
    unit             TEXT,
    normal_min       TEXT,
    normal_max       TEXT
);

CREATE TABLE staging_crops (
    crop_name       TEXT,
    crop_category   TEXT,
    description     TEXT
);

CREATE TABLE staging_farms (
    farm_name           TEXT,
    street_address      TEXT,
    city                TEXT,
    region              TEXT,
    country             TEXT,
    latitude            TEXT,
    longitude           TEXT,
    infrastructure_type TEXT,
    growing_system_type TEXT,
    floor_area_sq_m     TEXT,
    growing_beds        TEXT
);

CREATE TABLE staging_harvests (
    farm_name           TEXT,
    crop_name           TEXT,
    quality_grade       TEXT,
    weight_kg           TEXT,
    harvested_at        TEXT,
    logged_at           TEXT
);

CREATE TABLE staging_sensors (
    farm_name       TEXT,
    serial_number   TEXT,
    sensor_type     TEXT
);