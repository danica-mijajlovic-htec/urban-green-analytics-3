CREATE TABLE stg_reference_values(
    reference_type text,
    value text,
    description text,
    unit text,
    normal_min text,
    normal_max text
);

CREATE TABLE stg_crops(
    crop_name text,
    crop_category text,
    description text
);

CREATE TABLE stg_farms(
    farm_name text,
    street_address text,
    city text,
    region text,
    country text,
    latitude text,
    longitude text,
    infrastructure_type text,
    growing_system_type text,
    floor_area_sq_m text,
    growing_beds text
);

CREATE TABLE stg_sensors(
    farm_name text,
    serial_number text,
    sensor_type text
);

CREATE TABLE stg_harvests(
    farm_name text,
    crop_name text,
    quality_grade text,
    weight_kg text,
    harvested_at text,
    logged_at text
);

COPY stg_reference_values FROM '/data/reference_values.csv' WITH (FORMAT csv, HEADER MATCH);
COPY stg_crops            FROM '/data/crops_export.csv'      WITH (FORMAT csv, HEADER MATCH);
COPY stg_farms            FROM '/data/farms_export.csv'      WITH (FORMAT csv, HEADER MATCH);
COPY stg_sensors          FROM '/data/sensors_export.csv'    WITH (FORMAT csv, HEADER MATCH);
COPY stg_harvests         FROM '/data/harvests_export.csv'   WITH (FORMAT csv, HEADER MATCH);

