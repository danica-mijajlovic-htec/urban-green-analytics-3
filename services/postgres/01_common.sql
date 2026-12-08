-- Shared helper used by every table.
-- All timestamps in the platform are epoch seconds stored as bigint.

CREATE FUNCTION epoch_now() RETURNS bigint
    LANGUAGE sql STABLE
    AS $$ SELECT EXTRACT(EPOCH FROM now())::bigint $$;