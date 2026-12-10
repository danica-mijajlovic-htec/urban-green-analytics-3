-- One transaction, so NOW() is the same for every row. The files have no
-- timestamps (except harvests), so created_at and updated_at are the load time.

BEGIN;

INSERT INTO roles (name, description, created_at, updated_at)
SELECT DISTINCT value, description, EXTRACT(EPOCH FROM NOW())::BIGINT, EXTRACT(EPOCH FROM NOW())::BIGINT
FROM staging_reference_values
WHERE reference_type = 'role'
ORDER BY value;

INSERT INTO quality_grades (name, description, created_at, updated_at)
SELECT DISTINCT value, description, EXTRACT(EPOCH FROM NOW())::BIGINT, EXTRACT(EPOCH FROM NOW())::BIGINT
FROM staging_reference_values
WHERE reference_type = 'quality_grade'
ORDER BY value;

INSERT INTO sensor_types (name, description, unit, normal_min, normal_max, created_at, updated_at)
SELECT DISTINCT value, description, unit, normal_min::NUMERIC, normal_max::NUMERIC,
       EXTRACT(EPOCH FROM NOW())::BIGINT, EXTRACT(EPOCH FROM NOW())::BIGINT
FROM staging_reference_values
WHERE reference_type = 'sensor_type'
ORDER BY value;

INSERT INTO infrastructure_types (name, description, created_at, updated_at)
SELECT DISTINCT value, description, EXTRACT(EPOCH FROM NOW())::BIGINT, EXTRACT(EPOCH FROM NOW())::BIGINT
FROM staging_reference_values
WHERE reference_type = 'infrastructure_type'
ORDER BY value;

INSERT INTO growing_system_types (name, description, created_at, updated_at)
SELECT DISTINCT value, description, EXTRACT(EPOCH FROM NOW())::BIGINT, EXTRACT(EPOCH FROM NOW())::BIGINT
FROM staging_reference_values
WHERE reference_type = 'growing_system_type'
ORDER BY value;

INSERT INTO crop_categories (name, description, created_at, updated_at)
SELECT DISTINCT value, description, EXTRACT(EPOCH FROM NOW())::BIGINT, EXTRACT(EPOCH FROM NOW())::BIGINT
FROM staging_reference_values
WHERE reference_type = 'crop_category'
ORDER BY value;

-- the farms file repeats each city, DISTINCT gives one row per city
INSERT INTO cities (name, region,country, created_at, updated_at)
SELECT DISTINCT city, region, country, EXTRACT(EPOCH FROM NOW())::BIGINT, EXTRACT(EPOCH FROM NOW())::BIGINT
FROM staging_farms
ORDER BY city, region, country;


-- inner joins drop unmatched rows silently, the count checks at the end catch that
INSERT INTO farms (name, street_address, city_id, latitude, longitude,
                   infrastructure_type_id, growing_system_type_id,
                   floor_area_sq_m, growing_beds, created_at, updated_at)
SELECT s.farm_name, s.street_address, c.id, s.latitude::numeric, s.longitude::numeric,
       it.id, gst.id, s.floor_area_sq_m::integer, s.growing_beds::integer,
       EXTRACT(EPOCH FROM NOW())::BIGINT, EXTRACT(EPOCH FROM NOW())::BIGINT
FROM staging_farms s
JOIN cities c ON c.name = s.city AND c.region = s.region AND c.country = s.country
JOIN infrastructure_types it ON it.name = s.infrastructure_type
JOIN growing_system_types gst ON gst.name = s.growing_system_type
ORDER BY s.farm_name;

INSERT INTO crops (name, crop_category_id, description, created_at, updated_at)
SELECT s.crop_name, cc.id, s.description,
       EXTRACT(EPOCH FROM NOW())::BIGINT, EXTRACT(EPOCH FROM NOW())::BIGINT
FROM staging_crops s
JOIN crop_categories cc ON cc.name = s.crop_category
ORDER BY s.crop_name;

INSERT INTO sensors (farm_id, sensor_type_id, serial_number, created_at, updated_at)
SELECT f.id, st.id, s.serial_number,
       EXTRACT(EPOCH FROM NOW())::BIGINT, EXTRACT(EPOCH FROM NOW())::BIGINT
FROM staging_sensors s
JOIN farms f ON f.name = s.farm_name
JOIN sensor_types st ON st.name = s.sensor_type
ORDER BY s.serial_number;

-- created_at is logged_at and so is updated_at (no later change is recorded).
-- The Z means UTC, so the timestamptz cast doesn't depend on the server time zone.
INSERT INTO harvests (farm_id, crop_id, quality_grade_id, weight_kg,
                      harvested_at, created_at, updated_at)
SELECT f.id, c.id, qg.id, s.weight_kg::NUMERIC,
       EXTRACT(EPOCH FROM s.harvested_at::timestamptz)::BIGINT,
       EXTRACT(EPOCH FROM s.logged_at::timestamptz)::BIGINT,
       EXTRACT(EPOCH FROM s.logged_at::timestamptz)::BIGINT
FROM staging_harvests s
JOIN farms f ON f.name = s.farm_name
JOIN crops c ON c.name = s.crop_name
JOIN quality_grades qg ON qg.name = s.quality_grade
ORDER BY s.harvested_at, s.logged_at, f.id, c.id;


DO $$
BEGIN
    IF (SELECT COUNT(*) FROM roles) <>
       (SELECT COUNT(*) FROM staging_reference_values WHERE reference_type = 'role') THEN
        RAISE EXCEPTION 'roles: row count differs from the file';
    END IF;
    IF (SELECT COUNT(*) FROM quality_grades) <>
       (SELECT COUNT(*) FROM staging_reference_values WHERE reference_type = 'quality_grade') THEN
        RAISE EXCEPTION 'quality_grades: row count differs from the file';
    END IF;
    IF (SELECT COUNT(*) FROM infrastructure_types) <>
       (SELECT COUNT(*) FROM staging_reference_values WHERE reference_type = 'infrastructure_type') THEN
        RAISE EXCEPTION 'infrastructure_types: row count differs from the file';
    END IF;
    IF (SELECT COUNT(*) FROM growing_system_types) <>
       (SELECT COUNT(*) FROM staging_reference_values WHERE reference_type = 'growing_system_type') THEN
        RAISE EXCEPTION 'growing_system_types: row count differs from the file';
    END IF;
    IF (SELECT COUNT(*) FROM crop_categories) <>
       (SELECT COUNT(*) FROM staging_reference_values WHERE reference_type = 'crop_category') THEN
        RAISE EXCEPTION 'crop_categories: row count differs from the file';
    END IF;
    IF (SELECT COUNT(*) FROM sensor_types) <>
       (SELECT COUNT(*) FROM staging_reference_values WHERE reference_type = 'sensor_type') THEN
        RAISE EXCEPTION 'sensor_types: row count differs from the file';
    END IF;
    IF (SELECT COUNT(*) FROM cities) <>
       (SELECT COUNT(*) FROM (SELECT DISTINCT city, region, country FROM staging_farms) d) THEN
        RAISE EXCEPTION 'cities: row count differs from the file';
    END IF;
    IF (SELECT COUNT(*) FROM farms) <> (SELECT COUNT(*) FROM staging_farms) THEN
        RAISE EXCEPTION 'farms: row count differs from the file';
    END IF;
    IF (SELECT COUNT(*) FROM crops) <> (SELECT COUNT(*) FROM staging_crops) THEN
        RAISE EXCEPTION 'crops: row count differs from the file';
    END IF;
    IF (SELECT COUNT(*) FROM sensors) <> (SELECT COUNT(*) FROM staging_sensors) THEN
        RAISE EXCEPTION 'sensors: row count differs from the file';
    END IF;
    IF (SELECT COUNT(*) FROM harvests) <> (SELECT COUNT(*) FROM staging_harvests) THEN
        RAISE EXCEPTION 'harvests: row count differs from the file';
    END IF;
    -- a typo in reference_type matches no lookup table and would be lost silently
    IF (SELECT count(*) FROM roles)
     + (SELECT count(*) FROM quality_grades)
     + (SELECT count(*) FROM infrastructure_types)
     + (SELECT count(*) FROM growing_system_types)
     + (SELECT count(*) FROM crop_categories)
     + (SELECT count(*) FROM sensor_types)
       <> (SELECT count(*) FROM staging_reference_values) THEN
        RAISE EXCEPTION 'reference_values: some rows have an unknown reference_type';
    END IF;
END $$;

COMMIT;