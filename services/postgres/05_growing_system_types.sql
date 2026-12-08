-- Lookup: growing system types (vertical, tower, flat bed).
CREATE TABLE growing_system_types (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        varchar(100) NOT NULL UNIQUE,
    description text NOT NULL,
    created_at  bigint NOT NULL,
    updated_at  bigint NOT NULL,
    is_deleted  boolean NOT NULL DEFAULT false
);
