BEGIN;

INSERT INTO roles(name, description, created_at, updated_at, is_deleted) 
SELECT value, description, extract(epoch from now()), extract(epoch from now()), false
FROM staging_reference_values
WHERE reference_type='role'
ORDER BY value;

INSERT INTO quality_grades(name, description, created_at, updated_at, is_deleted) 
SELECT value, description, extract(epoch from now()), extract(epoch from now()), false
FROM staging_reference_values
WHERE reference_type='quality_grade'
ORDER BY value;

INSERT INTO sensor_types(name, description, unit, normal_min, normal_max, created_at, updated_at, is_deleted) 
SELECT value, description, unit, normal_min::NUMERIC(12,2), normal_max::NUMERIC(12,2), extract(epoch from now()), extract(epoch from now()), false
FROM staging_reference_values
WHERE reference_type='sensor_type'
ORDER BY value;

INSERT INTO infrastructure_types(name, description, created_at, updated_at, is_deleted) 
SELECT value, description, extract(epoch from now()), extract(epoch from now()), false
FROM staging_reference_values
WHERE reference_type='infrastructure_type'
ORDER BY value;

INSERT INTO growing_system_types(name, description, created_at, updated_at, is_deleted) 
SELECT value, description, extract(epoch from now()), extract(epoch from now()), false
FROM staging_reference_values
WHERE reference_type='growing_system_type'
ORDER BY value;

INSERT INTO crop_categories(name, description, created_at, updated_at, is_deleted) 
SELECT value, description, extract(epoch from now()), extract(epoch from now()), false
FROM staging_reference_values
WHERE reference_type='crop_category'
ORDER BY value;

INSERT INTO cities (name, region, country, created_at, updated_at, is_deleted)
SELECT DISTINCT city, region, country, extract(epoch FROM now())::bigint, extract(epoch FROM now())::bigint,false
FROM staging_farms
ORDER BY city, region, country;

INSERT INTO farms (name, street_address, city_id, latitude, longitude, infrastructure_type_id, growing_system_type_id, floor_area_sq_m, growing_beds, created_at, updated_at, is_deleted) 
SELECT sf.farm_name, sf.street_address, c.id, sf.latitude::NUMERIC(9,6), sf.longitude::NUMERIC(9,6), it.id, gst.id, sf.floor_area_sq_m::INTEGER, sf.growing_beds::INTEGER, extract(epoch FROM now())::bigint, extract(epoch FROM now())::bigint,false
FROM staging_farms sf
JOIN cities c
ON c.name=sf.city AND c.region=sf.region AND c.country=sf.country
JOIN infrastructure_types it
ON it.name=sf.infrastructure_type
JOIN growing_system_types gst
ON gst.name=sf.growing_system_type
ORDER BY sf.farm_name;

INSERT INTO crops (name, crop_category_id, description, created_at, updated_at, is_deleted)
SELECT sc.crop_name, cc.id, sc.description, extract(epoch FROM now())::bigint, extract(epoch FROM now())::bigint,false
FROM staging_crops sc
JOIN crop_categories cc
ON cc.name=sc.crop_category
ORDER BY sc.crop_name;

INSERT INTO sensors (farm_id, sensor_type_id, serial_number, created_at, updated_at, is_deleted)
SELECT f.id, st.id, ss.serial_number, extract(epoch FROM now())::bigint, extract(epoch FROM now())::bigint,false
FROM staging_sensors ss
JOIN farms f
ON f.name=ss.farm_name
JOIN sensor_types st
ON st.name=ss.sensor_type
ORDER BY ss.serial_number;

INSERT INTO harvests (farm_id, crop_id, quality_grade_id, weight_kg, harvested_at, created_at, updated_at, is_deleted)
SELECT f.id, c.id, qg.id, sh.weight_kg::NUMERIC(10,2), extract(epoch FROM sh.harvested_at::timestamptz)::bigint, extract(epoch FROM sh.logged_at::timestamptz)::bigint, extract(epoch FROM sh.logged_at::timestamptz)::bigint,false
FROM staging_harvests sh    
JOIN farms f
ON f.name=sh.farm_name
JOIN crops c
ON c.name=sh.crop_name
JOIN quality_grades qg
ON qg.name=sh.quality_grade
ORDER BY sh.harvested_at, sh.logged_at, sh.farm_name, sh.crop_name;


DO $$
DECLARE
  expected bigint;
  loaded   bigint;
BEGIN
  SELECT count(*) INTO expected FROM staging_farms;
  SELECT count(*) INTO loaded   FROM farms;
  IF loaded <> expected THEN
    RAISE EXCEPTION 'farms: % rows in the export, % loaded', expected, loaded;
  END IF;

  SELECT count(*) INTO expected FROM staging_crops;
  SELECT count(*) INTO loaded   FROM crops;
  IF loaded <> expected THEN
    RAISE EXCEPTION 'crops: % rows in the export, % loaded', expected, loaded;
  END IF;

  SELECT count(*) INTO expected FROM staging_sensors;
  SELECT count(*) INTO loaded   FROM sensors;
  IF loaded <> expected THEN
    RAISE EXCEPTION 'sensors: % rows in the export, % loaded', expected, loaded;
  END IF;

  SELECT count(*) INTO expected FROM staging_harvests;
  SELECT count(*) INTO loaded   FROM harvests;
  IF loaded <> expected THEN
    RAISE EXCEPTION 'harvests: % rows in the export, % loaded', expected, loaded;
  END IF;

  SELECT count(*) INTO expected FROM staging_reference_values;
  SELECT (SELECT count(*) FROM roles)
       + (SELECT count(*) FROM quality_grades)
       + (SELECT count(*) FROM sensor_types)
       + (SELECT count(*) FROM infrastructure_types)
       + (SELECT count(*) FROM growing_system_types)
       + (SELECT count(*) FROM crop_categories)
    INTO loaded;
  IF loaded <> expected THEN
    RAISE EXCEPTION 'reference values: % rows in the export, % loaded', expected, loaded;
  END IF;
END $$;

COMMIT;