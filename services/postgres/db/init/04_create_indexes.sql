-- Indexes
-- Postgres indexes PRIMARY KEY and UNIQUE columns automatically.
-- Only two more are added, on harvests, the largest table.

-- harvests: to find the harvests of a farm
CREATE INDEX idx_harvests_farm_id ON harvests (farm_id);

-- harvests: the pipelines only pick up rows changed since their last run,
-- so they filter by updated_at alone
CREATE INDEX idx_harvests_updated_at ON harvests (updated_at);

-- harvests: a farm's harvests in a time range, newest first. It replaces a
-- farm_id index, because the first column also serves a lookup by farm alone.
CREATE INDEX idx_harvests_farm_id_harvested_at ON harvests (farm_id, harvested_at, id);

-- harvests: the list is sorted by harvested_at, id. An index in the same order lets
-- Postgres read the first rows and stop, instead of sorting the whole table.
CREATE INDEX idx_harvests_harvested_at ON harvests (harvested_at, id);
