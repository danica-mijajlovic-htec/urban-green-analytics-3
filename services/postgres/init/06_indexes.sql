-- Indexes. Primary keys and unique constraints are indexed by Postgres
-- automatically; foreign keys are not, so they are indexed here.
 
-- Expected lookups
 
-- Looking up time when farms were harvested, when farm is given.
-- Index on (farm_id, harvested_at) sorts by farm_id first, then harvested_at, which is what we want for this query.
-- This index wouldn't work if we ask for harvests in a time range without specifying the farm, because the index is sorted by farm_id first.
CREATE INDEX harvests_farm_id_harvested_at_idx ON harvests (farm_id, harvested_at);
 
-- The next module's pipeline looks up harvests changed since its last run. We put index here so it doesn't have to scan the whole table.
-- The index is on updated_at, which is what the pipeline uses to find changed harvests.
-- Harvests is the only large table, so the other tables don't need this index.
CREATE INDEX harvests_updated_at_idx ON harvests (updated_at);
