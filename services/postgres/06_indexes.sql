-- Indexes. Postgres does not index foreign key columns on its own, and every
-- index slows down writes, so each one below has a reason.

-- sensors: "all sensors of a farm" is the main lookup, and the FK also speeds up
-- joins and parent checks.
CREATE INDEX sensors_farm_id_idx ON sensors (farm_id);

-- harvests: the API asks "harvests of one farm in a time range". One composite
-- index serves that query. Its leading column is farm_id, so it also covers the
-- foreign key and no separate farm_id index is needed.
CREATE INDEX harvests_farm_id_harvested_at_idx ON harvests (farm_id, harvested_at);

-- user_farms: "users that can access a farm" (the reverse of the unique index,
-- which starts with user_id). Partial, because queries only want active access.
CREATE INDEX user_farms_farm_id_idx ON user_farms (farm_id) WHERE NOT is_deleted;

-- harvests: the biggest table. Reports by crop and by quality grade across all
-- farms; both columns are also foreign keys.
CREATE INDEX harvests_crop_id_idx          ON harvests (crop_id);
CREATE INDEX harvests_quality_grade_id_idx ON harvests (quality_grade_id);

-- sensors: filter by sensor type; also the foreign key.
CREATE INDEX sensors_sensor_type_id_idx ON sensors (sensor_type_id);

-- farms: filters "farms in a city", "by infrastructure type", "by growing system".
-- Small table, so the main benefit is the foreign key check when a parent row
-- is deleted or changed.
CREATE INDEX farms_city_id_idx                ON farms (city_id);
CREATE INDEX farms_infrastructure_type_id_idx ON farms (infrastructure_type_id);
CREATE INDEX farms_growing_system_type_id_idx ON farms (growing_system_type_id);

-- crops: group and filter crops by category; also the foreign key.
CREATE INDEX crops_crop_category_id_idx ON crops (crop_category_id);

-- users: "all users with a role"; also the foreign key.
CREATE INDEX users_role_id_idx ON users (role_id);
