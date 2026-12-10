BEGIN;

INSERT INTO crop_categories (name, description, created_at, updated_at)
SELECT value, description,
       extract(epoch FROM now())::bigint, extract(epoch FROM now())::bigint
FROM stg_reference_values
WHERE reference_type = 'crop_category'
ORDER BY value;

INSERT INTO growing_system_types (name, description, created_at, updated_at)
SELECT value, description,
       extract(epoch FROM now())::bigint, extract(epoch FROM now())::bigint
FROM stg_reference_values
WHERE reference_type = 'growing_system_type'
ORDER BY value;

INSERT INTO infrastructure_types (name, description, created_at, updated_at)
SELECT value, description,
       extract(epoch FROM now())::bigint, extract(epoch FROM now())::bigint
FROM stg_reference_values
WHERE reference_type = 'infrastructure_type'
ORDER BY value;

INSERT INTO quality_grades (name, description, created_at, updated_at)
SELECT value, description,
       extract(epoch FROM now())::bigint, extract(epoch FROM now())::bigint
FROM stg_reference_values
WHERE reference_type = 'quality_grade'
ORDER BY value;

INSERT INTO sensor_types (name, description, unit, normal_min, normal_max, created_at, updated_at)
SELECT value, description, unit, normal_min::numeric, normal_max::numeric,
       extract(epoch FROM now())::bigint, extract(epoch FROM now())::bigint
FROM stg_reference_values
WHERE reference_type = 'sensor_type'
ORDER BY value;

DO $$
DECLARE r record;
BEGIN
  FOR r IN
    SELECT t, expected, actual FROM (VALUES
      ('crop_categories',
        (SELECT count(*) FROM stg_reference_values WHERE reference_type = 'crop_category'),
        (SELECT count(*) FROM crop_categories)),
      ('growing_system_types',
        (SELECT count(*) FROM stg_reference_values WHERE reference_type = 'growing_system_type'),
        (SELECT count(*) FROM growing_system_types)),
      ('infrastructure_types',
        (SELECT count(*) FROM stg_reference_values WHERE reference_type = 'infrastructure_type'),
        (SELECT count(*) FROM infrastructure_types)),
      ('quality_grades',
        (SELECT count(*) FROM stg_reference_values WHERE reference_type = 'quality_grade'),
        (SELECT count(*) FROM quality_grades)),
      ('sensor_types',
        (SELECT count(*) FROM stg_reference_values WHERE reference_type = 'sensor_type'),
        (SELECT count(*) FROM sensor_types))
    ) AS v(t, expected, actual)
    WHERE expected <> actual
  LOOP
    RAISE EXCEPTION 'Row count mismatch in %: expected %, got %', r.t, r.expected, r.actual;
  END LOOP;
END $$;

INSERT INTO roles (name, description, created_at, updated_at)
SELECT value, description,
       extract(epoch FROM now())::bigint, extract(epoch FROM now())::bigint
FROM stg_reference_values
WHERE reference_type = 'role'
ORDER BY value;

INSERT INTO cities (name, region, country, created_at, updated_at)
SELECT DISTINCT city, region, country,
       extract(epoch FROM now())::bigint, extract(epoch FROM now())::bigint
FROM stg_farms
ORDER BY country, region, city;

INSERT INTO crops (name, crop_category_id, description, created_at, updated_at)
SELECT s.crop_name, cc.id, s.description,
       extract(epoch FROM now())::bigint, extract(epoch FROM now())::bigint
FROM stg_crops s
JOIN crop_categories cc ON cc.name = s.crop_category
ORDER BY s.crop_name;

INSERT INTO farms (name, street_address, city_id, latitude, longitude,
                   infrastructure_type_id, growing_system_type_id,
                   floor_area_sq_m, growing_beds, created_at, updated_at)
SELECT s.farm_name, s.street_address, c.id,
       s.latitude::numeric, s.longitude::numeric,
       it.id, gs.id,
       s.floor_area_sq_m::integer, s.growing_beds::integer,
       extract(epoch FROM now())::bigint, extract(epoch FROM now())::bigint
FROM stg_farms s
JOIN cities c                ON c.name = s.city AND c.region = s.region AND c.country = s.country
JOIN infrastructure_types it ON it.name = s.infrastructure_type
JOIN growing_system_types gs ON gs.name = s.growing_system_type
ORDER BY s.farm_name, s.street_address;

DO $$
DECLARE r record;
BEGIN
  FOR r IN
    SELECT t, expected, actual FROM (VALUES
      ('roles',
        (SELECT count(*) FROM stg_reference_values WHERE reference_type = 'role'),
        (SELECT count(*) FROM roles)),
      ('cities',
        (SELECT count(*) FROM (SELECT DISTINCT city, region, country FROM stg_farms) d),
        (SELECT count(*) FROM cities)),
      ('crops',
        (SELECT count(*) FROM stg_crops),
        (SELECT count(*) FROM crops)),
      ('farms',
        (SELECT count(*) FROM stg_farms),
        (SELECT count(*) FROM farms))
    ) AS v(t, expected, actual)
    WHERE expected <> actual
  LOOP
    RAISE EXCEPTION 'Row count mismatch in %: expected %, got %', r.t, r.expected, r.actual;
  END LOOP;
END $$;

INSERT INTO sensors (farm_id, sensor_type_id, serial_number, created_at, updated_at)
SELECT f.id, st.id, s.serial_number,
       extract(epoch FROM now())::bigint, extract(epoch FROM now())::bigint
FROM stg_sensors s
JOIN farms f         ON f.name = s.farm_name
JOIN sensor_types st ON st.name = s.sensor_type
ORDER BY s.serial_number;

INSERT INTO harvests (farm_id, crop_id, quality_grade_id, weight_kg,
                      harvested_at, created_at, updated_at)
SELECT f.id, c.id, q.id, h.weight_kg::numeric,
       extract(epoch FROM h.harvested_at::timestamptz)::bigint,
       extract(epoch FROM h.logged_at::timestamptz)::bigint,
       extract(epoch FROM h.logged_at::timestamptz)::bigint
FROM stg_harvests h
JOIN farms f          ON f.name = h.farm_name
JOIN crops c          ON c.name = h.crop_name
JOIN quality_grades q ON q.name = h.quality_grade
ORDER BY h.harvested_at, h.logged_at, h.farm_name, h.crop_name;

DO $$
DECLARE r record;
BEGIN
  FOR r IN
    SELECT t, expected, actual FROM (VALUES
      ('sensors',  (SELECT count(*) FROM stg_sensors),  (SELECT count(*) FROM sensors)),
      ('harvests', (SELECT count(*) FROM stg_harvests), (SELECT count(*) FROM harvests))
    ) AS v(t, expected, actual)
    WHERE expected <> actual
  LOOP
    RAISE EXCEPTION 'Row count mismatch in %: expected %, got %', r.t, r.expected, r.actual;
  END LOOP;
END $$;

COMMIT;