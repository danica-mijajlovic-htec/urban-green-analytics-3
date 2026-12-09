BEGIN;

-- Foreign key indexes.
CREATE INDEX idx_farms_city_id
    ON farms (city_id);

CREATE INDEX idx_farms_infrastructure_type_id
    ON farms (infrastructure_type_id);

CREATE INDEX idx_farms_growing_system_type_id
    ON farms (growing_system_type_id);

CREATE INDEX idx_crops_crop_category_id
    ON crops (crop_category_id);

CREATE INDEX idx_sensors_farm_id
    ON sensors (farm_id);

CREATE INDEX idx_sensors_sensor_type_id
    ON sensors (sensor_type_id);

CREATE INDEX idx_harvests_farm_id
    ON harvests (farm_id);

CREATE INDEX idx_harvests_crop_id
    ON harvests (crop_id);

CREATE INDEX idx_harvests_quality_grade_id
    ON harvests (quality_grade_id);

CREATE INDEX idx_user_permissions_user_id
    ON user_permissions (user_id);

CREATE INDEX idx_user_permissions_role_id
    ON user_permissions (role_id);

CREATE INDEX idx_user_permissions_farm_id
    ON user_permissions (farm_id);

-- Prevent duplicate farm-specific role assignments.
CREATE UNIQUE INDEX uq_user_permissions_with_farm
    ON user_permissions (user_id, role_id, farm_id)
    WHERE farm_id IS NOT NULL;

-- Prevent duplicate global role assignments.
CREATE UNIQUE INDEX uq_user_permissions_without_farm
    ON user_permissions (user_id, role_id)
    WHERE farm_id IS NULL;

-- Support incremental extraction of harvest records.
-- Soft-deleted rows remain indexed so deletions can be propagated.
CREATE INDEX idx_harvests_updated_at
    ON harvests (updated_at);

COMMIT;