-- Core tables. They reference the lookup tables from script 01.

CREATE TABLE farms (
    id                     BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name                   VARCHAR(100)  NOT NULL UNIQUE,
    street_address         VARCHAR(200)  NOT NULL,
    city_id                BIGINT        NOT NULL REFERENCES cities (id),
    latitude               NUMERIC(9,6)  NOT NULL,
    longitude              NUMERIC(9,6)  NOT NULL,
    infrastructure_type_id BIGINT        NOT NULL REFERENCES infrastructure_types (id),
    growing_system_type_id BIGINT        NOT NULL REFERENCES growing_system_types (id),
    floor_area_sq_m        INTEGER       NOT NULL,
    growing_beds           INTEGER       NOT NULL,
    created_at             BIGINT        NOT NULL,
    updated_at             BIGINT        NOT NULL,
    is_deleted             BOOLEAN       NOT NULL DEFAULT false,
    CONSTRAINT farms_latitude_check   CHECK (latitude BETWEEN -90 AND 90),
    CONSTRAINT farms_longitude_check  CHECK (longitude BETWEEN -180 AND 180),
    CONSTRAINT farms_floor_area_check CHECK (floor_area_sq_m > 0),
    CONSTRAINT farms_growing_beds_check CHECK (growing_beds > 0) 
);

CREATE TABLE crops (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name             VARCHAR(100) NOT NULL UNIQUE,
    crop_category_id BIGINT       NOT NULL REFERENCES crop_categories (id),
    description      TEXT         NOT NULL,
    created_at       BIGINT       NOT NULL,
    updated_at       BIGINT       NOT NULL,
    is_deleted       BOOLEAN      NOT NULL DEFAULT false
);

CREATE TABLE sensors (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    farm_id        BIGINT       NOT NULL REFERENCES farms (id),
    sensor_type_id BIGINT       NOT NULL REFERENCES sensor_types (id),
    serial_number  VARCHAR(50)  NOT NULL UNIQUE,
    created_at     BIGINT       NOT NULL,
    updated_at     BIGINT       NOT NULL,
    is_deleted     BOOLEAN      NOT NULL DEFAULT false
);

CREATE TABLE harvests (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    farm_id          BIGINT        NOT NULL REFERENCES farms (id),
    crop_id          BIGINT        NOT NULL REFERENCES crops (id),
    quality_grade_id BIGINT        NOT NULL REFERENCES quality_grades (id),
    weight_kg        NUMERIC(10,2) NOT NULL,
    harvested_at     BIGINT        NOT NULL,
    created_at       BIGINT        NOT NULL,
    updated_at       BIGINT        NOT NULL,
    is_deleted       BOOLEAN       NOT NULL DEFAULT false,
    CONSTRAINT harvests_weight_check CHECK (weight_kg > 0),
    CONSTRAINT harvests_harvested_at_check CHECK (harvested_at <= created_at)
);
