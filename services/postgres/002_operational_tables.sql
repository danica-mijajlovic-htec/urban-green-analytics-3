BEGIN;

-- Farms and their infrastructure.
CREATE TABLE farms (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    street_address VARCHAR(200) NOT NULL,
    city_id BIGINT NOT NULL REFERENCES cities (id),
    latitude NUMERIC(9, 6) NOT NULL,
    longitude NUMERIC(9, 6) NOT NULL,
    infrastructure_type_id BIGINT NOT NULL
        REFERENCES infrastructure_types (id),
    growing_system_type_id BIGINT NOT NULL
        REFERENCES growing_system_types (id),
    floor_area_sq_m INTEGER NOT NULL,
    growing_beds INTEGER NOT NULL,
    created_at BIGINT NOT NULL,
    updated_at BIGINT NOT NULL,
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE,

    CONSTRAINT chk_farms_latitude
        CHECK (latitude BETWEEN -90 AND 90),

    CONSTRAINT chk_farms_longitude
        CHECK (longitude BETWEEN -180 AND 180),

    CONSTRAINT chk_farms_floor_area
        CHECK (floor_area_sq_m > 0),

    CONSTRAINT chk_farms_growing_beds
        CHECK (growing_beds > 0)
);

-- Crops grown by the company.
CREATE TABLE crops (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    crop_category_id BIGINT NOT NULL
        REFERENCES crop_categories (id),
    description TEXT NOT NULL,
    created_at BIGINT NOT NULL,
    updated_at BIGINT NOT NULL,
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE
);

-- Physical sensors installed on farms.
CREATE TABLE sensors (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    farm_id BIGINT NOT NULL REFERENCES farms (id),
    sensor_type_id BIGINT NOT NULL REFERENCES sensor_types (id),
    serial_number VARCHAR(50) NOT NULL UNIQUE,
    created_at BIGINT NOT NULL,
    updated_at BIGINT NOT NULL,
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE
);

-- Harvest events recorded on farms.
CREATE TABLE harvests (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    farm_id BIGINT NOT NULL REFERENCES farms (id),
    crop_id BIGINT NOT NULL REFERENCES crops (id),
    quality_grade_id BIGINT NOT NULL REFERENCES quality_grades (id),
    weight_kg NUMERIC(10, 2) NOT NULL,
    harvested_at BIGINT NOT NULL,
    created_at BIGINT NOT NULL,
    updated_at BIGINT NOT NULL,
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE,

    CONSTRAINT chk_harvests_weight
        CHECK (weight_kg > 0),

    CONSTRAINT chk_harvests_harvested_at
        CHECK (harvested_at <= created_at)
);

-- Authenticated API users.
CREATE TABLE users (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email VARCHAR(254) NOT NULL UNIQUE,
    full_name VARCHAR(150) NOT NULL,
    role_id BIGINT NOT NULL REFERENCES roles (id),
    password_hash VARCHAR(255) NOT NULL,
    created_at BIGINT NOT NULL,
    updated_at BIGINT NOT NULL,
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE
);

-- Farm assignments for API users.
CREATE TABLE user_farms (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users (id),
    farm_id BIGINT NOT NULL REFERENCES farms (id),
    created_at BIGINT NOT NULL,
    updated_at BIGINT NOT NULL,
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE,

    CONSTRAINT uq_user_farms_user_farm
        UNIQUE (user_id, farm_id)
);

COMMIT;