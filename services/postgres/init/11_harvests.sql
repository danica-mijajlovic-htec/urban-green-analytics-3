-- One row per harvest. harvested_at is when the crop was harvested,
-- created_at is when the harvest was logged (logged_at in the export).
CREATE TABLE harvests (
    id                bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    farm_id           bigint NOT NULL REFERENCES farms (id),
    crop_id           bigint NOT NULL REFERENCES crops (id),
    quality_grade_id  bigint NOT NULL REFERENCES quality_grades (id),
    weight_kg         numeric(10,2) NOT NULL,
    harvested_at      bigint NOT NULL,
    created_at        bigint NOT NULL,
    updated_at        bigint NOT NULL,
    is_deleted        boolean NOT NULL DEFAULT false,
    CONSTRAINT harvests_weight_check CHECK (weight_kg > 0),
    CONSTRAINT harvests_harvested_before_logged_check CHECK (harvested_at <= created_at)
);
