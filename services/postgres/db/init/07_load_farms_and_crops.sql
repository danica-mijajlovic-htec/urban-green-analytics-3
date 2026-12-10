-- Stage 2b: farms and crops. Names from the export are resolved to keys
-- of the tables loaded in 06. 09_check_seed_load.sql verifies that no row was lost in a join.

INSERT INTO farms (
    name, street_address, city_id, latitude, longitude,
    infrastructure_type_id, growing_system_type_id,
    floor_area_sq_m, growing_beds, created_at, updated_at
)
SELECT f.farm_name,
       f.street_address,
       c.id,
       f.latitude::numeric,
       f.longitude::numeric,
       it.id,
       gs.id,
       f.floor_area_sq_m::integer,
       f.growing_beds::integer,
       staging.migrated_at(),
       staging.migrated_at()
FROM staging.farms_export f
JOIN cities c
  ON c.name = f.city AND c.region = f.region AND c.country = f.country
JOIN infrastructure_types it ON it.name = f.infrastructure_type
JOIN growing_system_types gs ON gs.name = f.growing_system_type
ORDER BY f.farm_name;

INSERT INTO crops (name, crop_category_id, description, created_at, updated_at)
SELECT cr.crop_name,
       cc.id,
       cr.description,
       staging.migrated_at(),
       staging.migrated_at()
FROM staging.crops_export cr
JOIN crop_categories cc ON cc.name = cr.crop_category
ORDER BY cr.crop_name;
