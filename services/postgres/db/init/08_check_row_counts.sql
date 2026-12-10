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