-- Load operational seed data from the original CSV files.
-- Users and user permissions are loaded separately by the API.
-- Use deterministic ordering when inserting rows so identical source
-- files produce consistent generated IDs across fresh initializations.

BEGIN;

-- Stage raw CSV data before transformation.

CREATE TEMP TABLE staging_reference_values (
    reference_type TEXT,
    value          TEXT,
    description    TEXT,
    unit           TEXT,
    normal_min     TEXT,
    normal_max     TEXT
) ON COMMIT DROP;

CREATE TEMP TABLE staging_farms (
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
) ON COMMIT DROP;

CREATE TEMP TABLE staging_crops (
    crop_name     TEXT,
    crop_category TEXT,
    description   TEXT
) ON COMMIT DROP;

CREATE TEMP TABLE staging_sensors (
    farm_name     TEXT,
    serial_number TEXT,
    sensor_type   TEXT
) ON COMMIT DROP;

CREATE TEMP TABLE staging_harvests (
    farm_name     TEXT,
    crop_name     TEXT,
    quality_grade TEXT,
    weight_kg     TEXT,
    harvested_at  TEXT,
    logged_at     TEXT
) ON COMMIT DROP;

-- Load the original CSV files into staging tables.

COPY staging_reference_values
FROM '/data/reference_values.csv'
WITH (FORMAT csv, HEADER MATCH);

COPY staging_farms
FROM '/data/farms_export.csv'
WITH (FORMAT csv, HEADER MATCH);

COPY staging_crops
FROM '/data/crops_export.csv'
WITH (FORMAT csv, HEADER MATCH);

COPY staging_sensors
FROM '/data/sensors_export.csv'
WITH (FORMAT csv, HEADER MATCH);

COPY staging_harvests
FROM '/data/harvests_export.csv'
WITH (FORMAT csv, HEADER MATCH);


-- Transform staged data into the normalized operational schema.
-- Populate reference tables.

INSERT INTO roles (
    name,
    description,
    created_at,
    updated_at
)
SELECT
    value,
    description,
    FLOOR(EXTRACT(EPOCH FROM transaction_timestamp()))::bigint,
    FLOOR(EXTRACT(EPOCH FROM transaction_timestamp()))::bigint
FROM staging_reference_values
WHERE reference_type = 'role'
ORDER BY value;

INSERT INTO quality_grades (
    name,
    description,
    created_at,
    updated_at
)
SELECT
    value,
    description,
    FLOOR(EXTRACT(EPOCH FROM transaction_timestamp()))::bigint,
    FLOOR(EXTRACT(EPOCH FROM transaction_timestamp()))::bigint
FROM staging_reference_values
WHERE reference_type = 'quality_grade'
ORDER BY value;

INSERT INTO sensor_types (
    name,
    description,
    unit,
    normal_min,
    normal_max,
    created_at,
    updated_at
)
SELECT
    value,
    description,
    unit,
    normal_min::numeric(12,2),
    normal_max::numeric(12,2),
    FLOOR(EXTRACT(EPOCH FROM transaction_timestamp()))::bigint,
    FLOOR(EXTRACT(EPOCH FROM transaction_timestamp()))::bigint
FROM staging_reference_values
WHERE reference_type = 'sensor_type'
ORDER BY value;

INSERT INTO infrastructure_types (
    name,
    description,
    created_at,
    updated_at
)
SELECT
    value,
    description,
    FLOOR(EXTRACT(EPOCH FROM transaction_timestamp()))::bigint,
    FLOOR(EXTRACT(EPOCH FROM transaction_timestamp()))::bigint
FROM staging_reference_values
WHERE reference_type = 'infrastructure_type'
ORDER BY value;

INSERT INTO growing_system_types (
    name,
    description,
    created_at,
    updated_at
)
SELECT
    value,
    description,
    FLOOR(EXTRACT(EPOCH FROM transaction_timestamp()))::bigint,
    FLOOR(EXTRACT(EPOCH FROM transaction_timestamp()))::bigint
FROM staging_reference_values
WHERE reference_type = 'growing_system_type'
ORDER BY value;

INSERT INTO crop_categories (
    name,
    description,
    created_at,
    updated_at
)
SELECT
    value,
    description,
    FLOOR(EXTRACT(EPOCH FROM transaction_timestamp()))::bigint,
    FLOOR(EXTRACT(EPOCH FROM transaction_timestamp()))::bigint
FROM staging_reference_values
WHERE reference_type = 'crop_category'
ORDER BY value;

-- Extract unique cities from the farms export.

INSERT INTO cities (
    name,
    region,
    country,
    created_at,
    updated_at
)
SELECT DISTINCT
    city,
    region,
    country,
    FLOOR(EXTRACT(EPOCH FROM transaction_timestamp()))::bigint,
    FLOOR(EXTRACT(EPOCH FROM transaction_timestamp()))::bigint
FROM staging_farms
ORDER BY city, region, country;

-- Use LEFT JOIN when resolving foreign keys so unmatched source rows
-- fail on NOT NULL constraints instead of being silently discarded.

-- Populate farms by resolving reference names to foreign keys.

INSERT INTO farms (
    name,
    street_address,
    city_id,
    latitude,
    longitude,
    infrastructure_type_id,
    growing_system_type_id,
    floor_area_sq_m,
    growing_beds,
    created_at,
    updated_at
)
SELECT
    sf.farm_name,
    sf.street_address,
    c.id,
    sf.latitude::numeric(9,6),
    sf.longitude::numeric(9,6),
    it.id,
    gst.id,
    sf.floor_area_sq_m::integer,
    sf.growing_beds::integer,
    FLOOR(EXTRACT(EPOCH FROM transaction_timestamp()))::bigint,
    FLOOR(EXTRACT(EPOCH FROM transaction_timestamp()))::bigint
FROM staging_farms sf
LEFT JOIN cities c
    ON c.name = sf.city
    AND c.region = sf.region
    AND c.country = sf.country
LEFT JOIN infrastructure_types it
    ON it.name = sf.infrastructure_type
LEFT JOIN growing_system_types gst
    ON gst.name = sf.growing_system_type
ORDER BY sf.farm_name;

-- Populate crops by resolving category names to foreign keys.

INSERT INTO crops (
    name,
    crop_category_id,
    description,
    created_at,
    updated_at
)
SELECT
    sc.crop_name,
    cc.id,
    sc.description,
    FLOOR(EXTRACT(EPOCH FROM transaction_timestamp()))::bigint,
    FLOOR(EXTRACT(EPOCH FROM transaction_timestamp()))::bigint
FROM staging_crops sc
LEFT JOIN crop_categories cc
    ON cc.name = sc.crop_category
ORDER BY sc.crop_name;

-- Populate sensors by resolving farm and sensor type names.

INSERT INTO sensors (
    farm_id,
    sensor_type_id,
    serial_number,
    created_at,
    updated_at
)
SELECT
    f.id,
    st.id,
    ss.serial_number,
    FLOOR(EXTRACT(EPOCH FROM transaction_timestamp()))::bigint,
    FLOOR(EXTRACT(EPOCH FROM transaction_timestamp()))::bigint
FROM staging_sensors ss
LEFT JOIN farms f
    ON f.name = ss.farm_name
LEFT JOIN sensor_types st
    ON st.name = ss.sensor_type
ORDER BY ss.serial_number;

-- Populate harvests and preserve original harvest and logging timestamps.

INSERT INTO harvests (
    farm_id,
    crop_id,
    quality_grade_id,
    weight_kg,
    harvested_at,
    created_at,
    updated_at
)
SELECT
    f.id,
    c.id,
    qg.id,
    sh.weight_kg::numeric(10,2),
    FLOOR(EXTRACT(EPOCH FROM sh.harvested_at::timestamptz))::bigint,
    FLOOR(EXTRACT(EPOCH FROM sh.logged_at::timestamptz))::bigint,
    FLOOR(EXTRACT(EPOCH FROM sh.logged_at::timestamptz))::bigint
FROM staging_harvests sh
LEFT JOIN farms f
    ON f.name = sh.farm_name
LEFT JOIN crops c
    ON c.name = sh.crop_name
LEFT JOIN quality_grades qg
    ON qg.name = sh.quality_grade
ORDER BY
    sh.harvested_at::timestamptz,
    sh.logged_at::timestamptz,
    f.id,
    c.id,
    qg.id,
    sh.weight_kg::numeric(10,2);

-- Validate the loaded data before committing the transaction.

DO $$
DECLARE
    validation RECORD;
BEGIN
    -- Reject unknown reference types instead of silently skipping them.

    IF EXISTS (
        SELECT 1
        FROM staging_reference_values
        WHERE reference_type IS NULL
           OR reference_type NOT IN (
                'role',
                'quality_grade',
                'sensor_type',
                'infrastructure_type',
                'growing_system_type',
                'crop_category'
           )
    ) THEN
        RAISE EXCEPTION 'Unknown reference type in reference_values.csv';
    END IF;

    -- Compare expected and actual row counts for every loaded table.

    FOR validation IN
        SELECT *
        FROM (
            VALUES
                (
                    'roles',
                    (SELECT COUNT(*) FROM staging_reference_values
                     WHERE reference_type = 'role'),
                    (SELECT COUNT(*) FROM roles)
                ),
                (
                    'quality_grades',
                    (SELECT COUNT(*) FROM staging_reference_values
                     WHERE reference_type = 'quality_grade'),
                    (SELECT COUNT(*) FROM quality_grades)
                ),
                (
                    'sensor_types',
                    (SELECT COUNT(*) FROM staging_reference_values
                     WHERE reference_type = 'sensor_type'),
                    (SELECT COUNT(*) FROM sensor_types)
                ),
                (
                    'infrastructure_types',
                    (SELECT COUNT(*) FROM staging_reference_values
                     WHERE reference_type = 'infrastructure_type'),
                    (SELECT COUNT(*) FROM infrastructure_types)
                ),
                (
                    'growing_system_types',
                    (SELECT COUNT(*) FROM staging_reference_values
                     WHERE reference_type = 'growing_system_type'),
                    (SELECT COUNT(*) FROM growing_system_types)
                ),
                (
                    'crop_categories',
                    (SELECT COUNT(*) FROM staging_reference_values
                     WHERE reference_type = 'crop_category'),
                    (SELECT COUNT(*) FROM crop_categories)
                ),
                (
                    'cities',
                    (SELECT COUNT(DISTINCT (city, region, country))
                     FROM staging_farms),
                    (SELECT COUNT(*) FROM cities)
                ),
                (
                    'farms',
                    (SELECT COUNT(*) FROM staging_farms),
                    (SELECT COUNT(*) FROM farms)
                ),
                (
                    'crops',
                    (SELECT COUNT(*) FROM staging_crops),
                    (SELECT COUNT(*) FROM crops)
                ),
                (
                    'sensors',
                    (SELECT COUNT(*) FROM staging_sensors),
                    (SELECT COUNT(*) FROM sensors)
                ),
                (
                    'harvests',
                    (SELECT COUNT(*) FROM staging_harvests),
                    (SELECT COUNT(*) FROM harvests)
                )
        ) AS counts(table_name, expected_count, actual_count)
    LOOP
        IF validation.expected_count != validation.actual_count THEN
            RAISE EXCEPTION
                'Row count mismatch for %: expected %, got %',
                validation.table_name,
                validation.expected_count,
                validation.actual_count;
        END IF;

        RAISE NOTICE
            '%: % rows loaded successfully',
            validation.table_name,
            validation.actual_count;
    END LOOP;
END;
$$;

COMMIT;
