-- Indexes. Primary keys and unique constraints are indexed by Postgres
-- automatically; foreign keys are not, so they are indexed here.

-- Foreign keys
CREATE INDEX farms_city_id_idx                ON farms (city_id);
CREATE INDEX farms_infrastructure_type_id_idx ON farms (infrastructure_type_id);
CREATE INDEX farms_growing_system_type_id_idx ON farms (growing_system_type_id);

CREATE INDEX crops_crop_category_id_idx ON crops (crop_category_id);

CREATE INDEX sensors_farm_id_idx        ON sensors (farm_id);
CREATE INDEX sensors_sensor_type_id_idx ON sensors (sensor_type_id);

-- harvests.farm_id is covered by harvests_farm_id_harvested_at_idx below.
CREATE INDEX harvests_crop_id_idx          ON harvests (crop_id);
CREATE INDEX harvests_quality_grade_id_idx ON harvests (quality_grade_id);

CREATE INDEX users_role_id_idx ON users (role_id);

-- user_farms.user_id is covered by the unique constraint on (user_id, farm_id).
CREATE INDEX user_farms_farm_id_idx ON user_farms (farm_id);

-- Expected lookups

-- Looking up time when farms were harvested, when farm is given.
-- Index on (farm_id, harvested_at) sorts by farm_id first, then harvested_at, which is what we want for this query.
-- This index wouldn twork if we ask for harvests in a time range without specifying the farm, because the index is sorted by farm_id first. 
CREATE INDEX harvests_farm_id_harvested_at_idx ON harvests (farm_id, harvested_at);

-- The next module's pipeline looks up harvests changed since its last run. We put index here so it doesn't have to scan the whole table. 
-- The index is on updated_at, which is what the pipeline uses to find changed harvests.
-- Harvests is the only large table, so the other tables don't need this index.
CREATE INDEX harvests_updated_at_idx ON harvests (updated_at);
