-- Crops the company grows.
CREATE TABLE crops (
    id                bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name              varchar(100) NOT NULL UNIQUE,
    crop_category_id  bigint NOT NULL REFERENCES crop_categories (id),
    description       text NOT NULL,
    created_at        bigint NOT NULL,
    updated_at        bigint NOT NULL,
    is_deleted        boolean NOT NULL DEFAULT false
);
