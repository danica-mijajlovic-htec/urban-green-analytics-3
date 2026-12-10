-- Stage 4: the load is done and checked; staging is no longer needed.
-- CASCADE also drops the staging tables and staging.migrated_at().
DROP SCHEMA staging CASCADE;
