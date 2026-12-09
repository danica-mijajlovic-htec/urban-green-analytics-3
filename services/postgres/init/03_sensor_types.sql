-- Lookup: sensor types, with the unit and normal range of their readings.
CREATE TABLE sensor_types (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        varchar(100) NOT NULL UNIQUE,
    description text NOT NULL,
    unit        varchar(20) NOT NULL,
    normal_min  numeric(12,2) NOT NULL,
    normal_max  numeric(12,2) NOT NULL,
    created_at  bigint NOT NULL,
    updated_at  bigint NOT NULL,
    is_deleted  boolean NOT NULL DEFAULT false,
    CONSTRAINT sensor_types_normal_range_check CHECK (normal_min < normal_max)
);
