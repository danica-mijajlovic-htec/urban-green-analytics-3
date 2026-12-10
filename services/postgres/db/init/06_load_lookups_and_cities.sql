-- Stage 2a: lookup tables from reference_values, cities from the distinct farm locations.
-- These tables reference nothing, so they load first.

INSERT INTO roles (name, description, created_at, updated_at)
SELECT value, description, staging.migrated_at(), staging.migrated_at()
FROM staging.reference_values
WHERE reference_type = 'role';

INSERT INTO quality_grades (name, description, created_at, updated_at)
SELECT value, description, staging.migrated_at(), staging.migrated_at()
FROM staging.reference_values
WHERE reference_type = 'quality_grade';

INSERT INTO sensor_types (name, description, unit, normal_min, normal_max, created_at, updated_at)
SELECT value, description, unit, normal_min::numeric, normal_max::numeric,
       staging.migrated_at(), staging.migrated_at()
FROM staging.reference_values
WHERE reference_type = 'sensor_type';

INSERT INTO infrastructure_types (name, description, created_at, updated_at)
SELECT value, description, staging.migrated_at(), staging.migrated_at()
FROM staging.reference_values
WHERE reference_type = 'infrastructure_type';

INSERT INTO growing_system_types (name, description, created_at, updated_at)
SELECT value, description, staging.migrated_at(), staging.migrated_at()
FROM staging.reference_values
WHERE reference_type = 'growing_system_type';

INSERT INTO crop_categories (name, description, created_at, updated_at)
SELECT value, description, staging.migrated_at(), staging.migrated_at()
FROM staging.reference_values
WHERE reference_type = 'crop_category';

INSERT INTO cities (name, region, country, created_at, updated_at)
SELECT DISTINCT city, region, country, staging.migrated_at(), staging.migrated_at()
FROM staging.farms_export
ORDER BY country, region, city;
