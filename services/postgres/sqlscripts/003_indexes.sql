BEGIN;

-- Support farm-scoped harvest queries.
CREATE INDEX idx_harvests_farm_id
    ON harvests (farm_id);

-- Support incremental extraction of harvest records.
-- Soft-deleted rows remain indexed so deletions can be propagated.
CREATE INDEX idx_harvests_updated_at
    ON harvests (updated_at);

COMMIT;