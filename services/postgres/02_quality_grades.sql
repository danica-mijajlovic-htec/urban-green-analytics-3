-- Lookup: harvest quality grades (Grade A to Grade E).
CREATE TABLE quality_grades (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        varchar(100) NOT NULL UNIQUE,
    description text NOT NULL,
    created_at  bigint NOT NULL,
    updated_at  bigint NOT NULL,
    is_deleted  boolean NOT NULL DEFAULT false
);
