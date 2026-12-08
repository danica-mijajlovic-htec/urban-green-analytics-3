-- Runs after all tables are created.
-- Postgres indexes primary keys and unique constraints automatically, but not foreign keys.
-- Without an index, joins from the parent side ("all sensors of farm 7") and FK checks on 
-- delete/update scan the whole child table.

-- Lookup tables (roles, cities, *_types, crop_categories, quality_grades) are
-- small, so they get nothing beyond their primary and unique keys.


-- users 

CREATE INDEX idx_users_role_id ON users (role_id);

-- farms

CREATE INDEX idx_farms_city_id ON farms (city_id);
CREATE INDEX idx_farms_infrastructure_type_id ON farms (infrastructure_type_id);
CREATE INDEX idx_farms_growing_system_type_id ON farms (growing_system_type_id);

-- harvests

CREATE INDEX idx_harvests_crop_id ON harvests (crop_id);
CREATE INDEX idx_harvests_quality_grade_id ON harvests (quality_grade_id);
CREATE INDEX idx_harvests_farm_id_harvested_at ON harvests (farm_id, harvested_at);
CREATE INDEX idx_harvests_harvested_at ON harvests (harvested_at);
CREATE INDEX idx_harvests_updated_at ON harvests (updated_at);

-- crops

CREATE INDEX idx_crops_crop_category_id ON crops (crop_category_id);

-- sensors

CREATE INDEX idx_sensors_farm_id ON sensors (farm_id);
CREATE INDEX idx_sensors_sensor_type_id ON sensors (sensor_type_id);

-- user_farms
-- user_id has no index of its own: the unique constraint (user_id, farm_id)
-- starts with user_id, so its index already serves it.

CREATE INDEX idx_user_farms_farm_id ON user_farms (farm_id);
