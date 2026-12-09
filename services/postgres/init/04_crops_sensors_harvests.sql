
CREATE TABLE crops (
    id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name             varchar(100) NOT NULL,
    crop_category_id bigint       NOT NULL REFERENCES crop_categories (id),
    description      text         NOT NULL,
    created_at       bigint       NOT NULL DEFAULT epoch_now(),
    updated_at       bigint       NOT NULL DEFAULT epoch_now(),
    is_deleted       boolean      NOT NULL DEFAULT false,
    CONSTRAINT crops_name_uq UNIQUE (name)
);


CREATE TABLE sensors (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    farm_id        bigint      NOT NULL REFERENCES farms (id),
    sensor_type_id bigint      NOT NULL REFERENCES sensor_types (id),
    serial_number  varchar(50) NOT NULL,
    created_at     bigint      NOT NULL DEFAULT epoch_now(),
    updated_at     bigint      NOT NULL DEFAULT epoch_now(),
    is_deleted     boolean     NOT NULL DEFAULT false,
    CONSTRAINT sensors_serial_number_uq UNIQUE (serial_number)

);

CREATE TABLE harvests (
    id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    farm_id          bigint        NOT NULL REFERENCES farms (id),
    crop_id          bigint        NOT NULL REFERENCES crops (id),
    quality_grade_id bigint        NOT NULL REFERENCES quality_grades (id),
    weight_kg        numeric(10,2) NOT NULL,
    harvested_at     bigint        NOT NULL,
    created_at       bigint        NOT NULL DEFAULT epoch_now(),
    updated_at       bigint        NOT NULL DEFAULT epoch_now(),
    is_deleted       boolean       NOT NULL DEFAULT false,
    CONSTRAINT harvests_weight_kg_ck    CHECK (weight_kg > 0),
    CONSTRAINT harvests_harvested_at_ck CHECK (harvested_at <= created_at)
);

