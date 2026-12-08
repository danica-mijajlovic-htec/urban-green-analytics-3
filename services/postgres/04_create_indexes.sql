-- Postgres indexes PRIMARY KEY and UNIQUE columns automatically, but not foreign key columns. 
-- So we add those here, plus the indexes for the lookups we expect.

-- farms: to find farms by city or by type
CREATE INDEX idx_farms_city_id ON farms (city_id);
CREATE INDEX idx_farms_infrastructure_type_id ON farms (infrastructure_type_id);
CREATE INDEX idx_farms_growing_system_type_id ON farms (growing_system_type_id);

-- crops: to find crops by category
CREATE INDEX idx_crops_crop_category_id ON crops (crop_category_id);

-- sensors: to find sensors by farm or by type
CREATE INDEX idx_sensors_farm_id ON sensors (farm_id);
CREATE INDEX idx_sensors_sensor_type_id ON sensors (sensor_type_id);

-- harvests: to find the harvests of a farm, also inside a date range
-- (this also covers searching by farm_id only)
CREATE INDEX idx_harvests_farm_id_harvested_at ON harvests (farm_id, harvested_at);

-- harvests: the pipelines only pick up rows changed since their last run,
-- so they filter by updated_at. harvests is the largest table, and without
-- this index every run would read the whole table.
CREATE INDEX idx_harvests_farm_id_updated_at ON harvests (farm_id, updated_at);

-- harvests: to find harvests by crop or by quality grade
CREATE INDEX idx_harvests_crop_id ON harvests (crop_id);
CREATE INDEX idx_harvests_quality_grade_id ON harvests (quality_grade_id);

-- users: to find users by role
CREATE INDEX idx_users_role_id ON users (role_id);

-- user_farms: to find the users of a farm.
-- No index for user_id, because UNIQUE (user_id, farm_id) already covers it.
CREATE INDEX idx_user_farms_farm_id ON user_farms (farm_id);