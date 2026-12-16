-- Indexes for the harvest list endpoint (GET /v1/harvests).
--
-- Every API query leaves deleted rows out with "is_deleted IS false",
-- so the indexes hold only those rows and use that exact condition:
-- a partial index on "is_deleted = false" is not used by the planner
-- for an "IS false" query. Each index ends with id, the tie-breaker
-- every sort uses, so a page needs no sort step.

-- The default list, newest first, and every harvest time range.
CREATE INDEX idx_harvests_harvested_at
    ON harvests (harvested_at DESC, id DESC)
    WHERE is_deleted IS false;

-- The harvests of one farm, newest first.
CREATE INDEX idx_harvests_farm_harvested_at
    ON harvests (farm_id, harvested_at DESC, id DESC)
    WHERE is_deleted IS false;

-- The heaviest harvests first.
CREATE INDEX idx_harvests_weight
    ON harvests (weight_kg DESC, id DESC)
    WHERE is_deleted IS false;