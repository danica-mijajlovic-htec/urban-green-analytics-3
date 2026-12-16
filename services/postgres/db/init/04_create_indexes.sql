-- Indexes
-- Postgres indexes PRIMARY KEY and UNIQUE columns automatically.
-- Only four more are added, on harvests, the largest table.

-- harvests: to find the harvests of a farm
CREATE INDEX idx_harvests_farm_id ON harvests (farm_id);

-- harvests: the pipelines only pick up rows changed since their last run,
-- so they filter by updated_at alone
CREATE INDEX idx_harvests_updated_at ON harvests (updated_at);

-- harvests: the list shows the newest harvests first and hides
-- deleted ones, so the index follows that order and skips them
CREATE INDEX idx_harvests_harvested_at
    ON harvests (harvested_at DESC, id DESC)
    WHERE is_deleted IS false;

-- harvests: the list can also show the heaviest harvests first
CREATE INDEX idx_harvests_weight
    ON harvests (weight_kg DESC, id DESC)
    WHERE is_deleted IS false;