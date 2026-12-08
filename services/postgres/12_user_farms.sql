CREATE TABLE user_farms (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id BIGINT NOT NULL,
    farm_id BIGINT NOT NULL,
    created_at BIGINT NOT NULL,
    updated_at BIGINT NOT NULL,
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
    CONSTRAINT user_farms_user_id_fk FOREIGN KEY (user_id) REFERENCES users(id),
    CONSTRAINT user_farms_farm_id_fk FOREIGN KEY (farm_id) REFERENCES farms(id),
    CONSTRAINT user_farms_user_id_farm_id_key UNIQUE (user_id, farm_id)
);