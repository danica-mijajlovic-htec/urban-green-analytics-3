-- Cities with their region and country. Region and country depend on the city,
-- not on the farm, so they live here (third normal form).
CREATE TABLE cities (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        varchar(100) NOT NULL,
    region      varchar(100) NOT NULL,
    country     varchar(100) NOT NULL,
    created_at  bigint NOT NULL,
    updated_at  bigint NOT NULL,
    is_deleted  boolean NOT NULL DEFAULT false,
    CONSTRAINT cities_name_region_country_key UNIQUE (name, region, country)
);
