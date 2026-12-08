-- Lookup: farm infrastructure types (hydroponic, aeroponic).
CREATE TABLE infrastructure_types (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        varchar(100) NOT NULL UNIQUE,
    description text NOT NULL,
    created_at  bigint NOT NULL,
    updated_at  bigint NOT NULL,
    is_deleted  boolean NOT NULL DEFAULT false
);
