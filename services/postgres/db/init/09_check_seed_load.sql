-- Stage 3: the load must notice its own mistakes. Every loaded table is compared
-- with its source in staging; a row lost in a join, or duplicated by one, fails the init.

DO $$
DECLARE
    r record;
BEGIN
    FOR r IN
        SELECT 'roles' AS tbl,
               (SELECT count(*) FROM roles) AS loaded,
               (SELECT count(*) FROM staging.reference_values WHERE reference_type = 'role') AS source
        UNION ALL
        SELECT 'quality_grades',
               (SELECT count(*) FROM quality_grades),
               (SELECT count(*) FROM staging.reference_values WHERE reference_type = 'quality_grade')
        UNION ALL
        SELECT 'sensor_types',
               (SELECT count(*) FROM sensor_types),
               (SELECT count(*) FROM staging.reference_values WHERE reference_type = 'sensor_type')
        UNION ALL
        SELECT 'infrastructure_types',
               (SELECT count(*) FROM infrastructure_types),
               (SELECT count(*) FROM staging.reference_values WHERE reference_type = 'infrastructure_type')
        UNION ALL
        SELECT 'growing_system_types',
               (SELECT count(*) FROM growing_system_types),
               (SELECT count(*) FROM staging.reference_values WHERE reference_type = 'growing_system_type')
        UNION ALL
        SELECT 'crop_categories',
               (SELECT count(*) FROM crop_categories),
               (SELECT count(*) FROM staging.reference_values WHERE reference_type = 'crop_category')
        UNION ALL
        SELECT 'cities',
               (SELECT count(*) FROM cities),
               (SELECT count(DISTINCT (city, region, country)) FROM staging.farms_export)
        UNION ALL
        SELECT 'farms',
               (SELECT count(*) FROM farms),
               (SELECT count(*) FROM staging.farms_export)
        UNION ALL
        SELECT 'crops',
               (SELECT count(*) FROM crops),
               (SELECT count(*) FROM staging.crops_export)
        UNION ALL
        SELECT 'sensors',
               (SELECT count(*) FROM sensors),
               (SELECT count(*) FROM staging.sensors_export)
        UNION ALL
        SELECT 'harvests',
               (SELECT count(*) FROM harvests),
               (SELECT count(*) FROM staging.harvests_export)
    LOOP
        IF r.loaded <> r.source THEN
            RAISE EXCEPTION 'seed load: % has % rows, source has %', r.tbl, r.loaded, r.source;
        END IF;
        RAISE NOTICE 'seed load: % % rows, matches source', r.tbl, r.loaded;
    END LOOP;
END $$;

-- The time between harvest and logging must survive the conversion to epoch seconds.
DO $$
DECLARE
    loaded_gap bigint;
    source_gap bigint;
BEGIN
    SELECT sum(created_at - harvested_at) INTO loaded_gap FROM harvests;
    SELECT sum(extract(epoch FROM logged_at::timestamptz - harvested_at::timestamptz))::bigint
      INTO source_gap FROM staging.harvests_export;
    IF loaded_gap <> source_gap THEN
        RAISE EXCEPTION 'seed load: harvest gaps sum to % s, source sums to % s', loaded_gap, source_gap;
    END IF;
    RAISE NOTICE 'seed load: harvest gaps preserved (% s in total)', loaded_gap;
END $$;
