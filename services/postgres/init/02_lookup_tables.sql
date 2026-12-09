-- Lookup tables: small reference lists that other tables point to.
-- A name is unique only among rows, deleted ones included. A deleted row is restored, not recreated.

CREATE TABLE roles (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        varchar(100) NOT NULL,
    description text         NOT NULL,
    created_at  bigint       NOT NULL DEFAULT epoch_now(),
    updated_at  bigint       NOT NULL DEFAULT epoch_now(),
    is_deleted  boolean      NOT NULL DEFAULT false,

    CONSTRAINT roles_name_uq UNIQUE (name)

);

CREATE TABLE quality_grades (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        varchar(100) NOT NULL,
    description text         NOT NULL,
    created_at  bigint       NOT NULL DEFAULT epoch_now(),
    updated_at  bigint       NOT NULL DEFAULT epoch_now(),
    is_deleted  boolean      NOT NULL DEFAULT false,

    CONSTRAINT quality_grades_name_uq UNIQUE (name)
);

CREATE TABLE infrastructure_types (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        varchar(100) NOT NULL,
    description text         NOT NULL,
    created_at  bigint       NOT NULL DEFAULT epoch_now(),
    updated_at  bigint       NOT NULL DEFAULT epoch_now(),
    is_deleted  boolean      NOT NULL DEFAULT false,

    CONSTRAINT infrastructure_types_name_uq UNIQUE (name)
);

CREATE TABLE growing_system_types (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        varchar(100) NOT NULL,
    description text         NOT NULL,
    created_at  bigint       NOT NULL DEFAULT epoch_now(),
    updated_at  bigint       NOT NULL DEFAULT epoch_now(),
    is_deleted  boolean      NOT NULL DEFAULT false,

    CONSTRAINT growing_system_types_name_uq UNIQUE (name)
);

CREATE TABLE crop_categories (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        varchar(100) NOT NULL,
    description text         NOT NULL,
    created_at  bigint       NOT NULL DEFAULT epoch_now(),
    updated_at  bigint       NOT NULL DEFAULT epoch_now(),
    is_deleted  boolean      NOT NULL DEFAULT false,

    CONSTRAINT crop_categories_name_uq UNIQUE (name)
);

CREATE TABLE sensor_types (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        varchar(100)  NOT NULL,
    description text          NOT NULL,
    unit        varchar(20)   NOT NULL,
    normal_min  numeric(12,2) NOT NULL,
    normal_max  numeric(12,2) NOT NULL,
    created_at  bigint        NOT NULL DEFAULT epoch_now(),
    updated_at  bigint        NOT NULL DEFAULT epoch_now(),
    is_deleted  boolean       NOT NULL DEFAULT false,
    CONSTRAINT sensor_types_normal_range_ck CHECK (normal_min < normal_max),
    CONSTRAINT sensor_types_name_uq UNIQUE (name)
);
