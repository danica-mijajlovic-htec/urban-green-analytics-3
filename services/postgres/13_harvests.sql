CREATE TABLE harvests (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    farm_id BIGINT NOT NULL,
    crop_id BIGINT NOT NULL,
    quality_grade_id BIGINT NOT NULL,
    weight_kg NUMERIC(10,2) NOT NULL,
    harvested_at BIGINT NOT NULL,
    created_at BIGINT NOT NULL,
    updated_at BIGINT NOT NULL,
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
    CONSTRAINT harvests_farm_id_fk FOREIGN KEY (farm_id) REFERENCES farms(id),
    CONSTRAINT harvests_crop_id_fk FOREIGN KEY (crop_id) REFERENCES crops(id),
    CONSTRAINT harvests_quality_grade_id_fk FOREIGN KEY (quality_grade_id) REFERENCES quality_grades(id),
    CONSTRAINT harvests_weight_positive CHECK (weight_kg > 0),
    CONSTRAINT harvests_harvested_at_before_created_at CHECK (harvested_at <= created_at)
);