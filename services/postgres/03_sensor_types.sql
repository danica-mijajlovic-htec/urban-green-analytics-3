CREATE TABLE sensor_types (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    description TEXT NOT NULL,
    unit VARCHAR(20) NOT NULL,
    normal_min NUMERIC(12,2) NOT NULL,
    normal_max NUMERIC(12,2) NOT NULL,
    created_at BIGINT NOT NULL,
    updated_at BIGINT NOT NULL,
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
    CONSTRAINT sensor_types_normal_range CHECK (normal_min < normal_max)
);