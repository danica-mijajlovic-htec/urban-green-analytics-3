-- Runs after all tables are created.
-- Postgres indexes primary keys and unique constraints automatically, but not foreign keys.
-- Foreign keys are left unindexed for now: the tables are small, so scans are cheap.

-- harvests

CREATE INDEX idx_harvests_farm_id_harvested_at ON harvests (farm_id, harvested_at);
CREATE INDEX idx_harvests_updated_at ON harvests (updated_at);
