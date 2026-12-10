-- Lookup tables and cities (created first because other tables reference them)
-- Conventions: UTC epoch timestamps (bigint), soft delete via is_deleted,
-- database-generated primary keys.

CREATE TABLE roles (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        VARCHAR(100) NOT NULL UNIQUE,
    description TEXT         NOT NULL,
    created_at  BIGINT       NOT NULL,
    updated_at  BIGINT       NOT NULL,
    is_deleted  BOOLEAN      NOT NULL DEFAULT false
);

CREATE TABLE quality_grades (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        VARCHAR(100) NOT NULL UNIQUE,
    description TEXT         NOT NULL,
    created_at  BIGINT       NOT NULL,
    updated_at  BIGINT       NOT NULL,
    is_deleted  BOOLEAN      NOT NULL DEFAULT false
);

CREATE TABLE sensor_types (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        VARCHAR(100)    NOT NULL UNIQUE,
    description TEXT            NOT NULL,
    unit        VARCHAR(20)     NOT NULL,
    normal_min  NUMERIC(12,2)   NOT NULL,
    normal_max  NUMERIC(12,2)   NOT NULL,
    created_at  BIGINT          NOT NULL,
    updated_at  BIGINT          NOT NULL,
    is_deleted  BOOLEAN         NOT NULL DEFAULT false,
    CONSTRAINT  sensor_types_normal_range_check CHECK (normal_min < normal_max)
);

CREATE TABLE infrastructure_types (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        VARCHAR(100) NOT NULL UNIQUE,
    description TEXT         NOT NULL,
    created_at  BIGINT       NOT NULL,
    updated_at  BIGINT       NOT NULL,
    is_deleted  BOOLEAN      NOT NULL DEFAULT false
);

CREATE TABLE growing_system_types (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        VARCHAR(100) NOT NULL UNIQUE,
    description TEXT         NOT NULL,
    created_at  BIGINT       NOT NULL,
    updated_at  BIGINT       NOT NULL,
    is_deleted  BOOLEAN      NOT NULL DEFAULT false
);

CREATE TABLE crop_categories (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        VARCHAR(100) NOT NULL UNIQUE,
    description TEXT         NOT NULL,
    created_at  BIGINT       NOT NULL,
    updated_at  BIGINT       NOT NULL,
    is_deleted  BOOLEAN      NOT NULL DEFAULT false
);

CREATE TABLE cities (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        VARCHAR(100) NOT NULL,
    region      VARCHAR(100) NOT NULL,
    country     VARCHAR(100) NOT NULL,
    created_at  BIGINT       NOT NULL,
    updated_at  BIGINT       NOT NULL,
    is_deleted  BOOLEAN      NOT NULL DEFAULT false,
    CONSTRAINT  cities_name_region_country_key UNIQUE (name, region, country)
);