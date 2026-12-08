
CREATE TABLE cities (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name       varchar(100) NOT NULL,
    region     varchar(100) NOT NULL,
    country    varchar(100) NOT NULL,
    created_at bigint       NOT NULL DEFAULT epoch_now(),
    updated_at bigint       NOT NULL DEFAULT epoch_now(),
    is_deleted boolean      NOT NULL DEFAULT false,
    CONSTRAINT cities_name_region_country_uq UNIQUE (name, region, country)

);

CREATE TABLE farms (
    id                     bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name                   varchar(100) NOT NULL,
    street_address         varchar(200) NOT NULL,
    city_id                bigint       NOT NULL REFERENCES cities (id),
    latitude               numeric(9,6) NOT NULL,
    longitude              numeric(9,6) NOT NULL,
    infrastructure_type_id bigint       NOT NULL REFERENCES infrastructure_types (id),
    growing_system_type_id bigint       NOT NULL REFERENCES growing_system_types (id),
    floor_area_sq_m        integer      NOT NULL,
    growing_beds           integer      NOT NULL,
    created_at             bigint       NOT NULL DEFAULT epoch_now(),
    updated_at             bigint       NOT NULL DEFAULT epoch_now(),
    is_deleted             boolean      NOT NULL DEFAULT false,
    CONSTRAINT farms_latitude_ck     CHECK (latitude  BETWEEN -90  AND 90),
    CONSTRAINT farms_longitude_ck    CHECK (longitude BETWEEN -180 AND 180),
    CONSTRAINT farms_floor_area_ck   CHECK (floor_area_sq_m > 0),
    CONSTRAINT farms_growing_beds_ck CHECK (growing_beds > 0),
    CONSTRAINT farms_name_uq UNIQUE (name)
);