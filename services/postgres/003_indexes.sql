BEGIN;

-- Support farm lookups by city.
CREATE INDEX idx_farms_city_id
    ON farms (city_id);

-- Support farm filtering and joins by infrastructure type.
CREATE INDEX idx_farms_infrastructure_type_id
    ON farms (infrastructure_type_id);

-- Support farm filtering and joins by growing system type.
CREATE INDEX idx_farms_growing_system_type_id
    ON farms (growing_system_type_id);

-- Support crop filtering and joins by category.
CREATE INDEX idx_crops_crop_category_id
    ON crops (crop_category_id);

-- Support farm-scoped sensor lookups.
CREATE INDEX idx_sensors_farm_id
    ON sensors (farm_id);

-- Support sensor filtering and joins by sensor type.
CREATE INDEX idx_sensors_sensor_type_id
    ON sensors (sensor_type_id);

-- Support farm-scoped harvest queries over a time range.
-- The leading farm_id column also covers the foreign key.
CREATE INDEX idx_harvests_farm_harvested_at
    ON harvests (farm_id, harvested_at);

-- Support harvest lookups and joins by crop.
CREATE INDEX idx_harvests_crop_id
    ON harvests (crop_id);

-- Support harvest filtering and joins by quality grade.
CREATE INDEX idx_harvests_quality_grade_id
    ON harvests (quality_grade_id);

-- Support user filtering and joins by role.
CREATE INDEX idx_users_role_id
    ON users (role_id);

-- Support reverse lookups of users assigned to a farm.
-- The UNIQUE (user_id, farm_id) constraint already covers user_id.
CREATE INDEX idx_user_farms_farm_id
    ON user_farms (farm_id);

-- Support incremental extraction into analytical storage.
-- Soft-deleted rows remain indexed so deletions can be propagated.
CREATE INDEX idx_farms_updated_at
    ON farms (updated_at);

CREATE INDEX idx_crops_updated_at
    ON crops (updated_at);

CREATE INDEX idx_sensors_updated_at
    ON sensors (updated_at);

CREATE INDEX idx_harvests_updated_at
    ON harvests (updated_at);

COMMIT;