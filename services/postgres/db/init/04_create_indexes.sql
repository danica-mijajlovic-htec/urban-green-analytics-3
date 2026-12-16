-- Indexes
-- Postgres indexes PRIMARY KEY and UNIQUE columns automatically.
-- Only two more are added, on harvests, the largest table.

-- harvests: to find the harvests of a farm
CREATE INDEX idx_harvests_farm_id ON harvests (farm_id);

-- harvests: the pipelines only pick up rows changed since their last run,
-- so they filter by updated_at alone
CREATE INDEX idx_harvests_updated_at ON harvests (updated_at);

-- harvests: the API lists harvests newest first, optionally filtered by
-- crop, grade or harvest time. Partial, because every API query hides
-- deleted rows. Matches ORDER BY harvested_at DESC, id DESC, so the
-- planner reads the index in order and stops after one page.
CREATE INDEX idx_harvests_harvested
ON harvests (harvested_at DESC, id DESC)
WHERE is_deleted IS FALSE;

-- harvests: the same list for one farm, with a harvest time range.
CREATE INDEX idx_harvests_farm_harvested
ON harvests (farm_id, harvested_at DESC, id DESC)
WHERE is_deleted IS FALSE;
