CREATE TABLE user_permissions (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id BIGINT NOT NULL,
    farm_id BIGINT,
    role_id BIGINT NOT NULL,
    created_at BIGINT NOT NULL,
    updated_at BIGINT NOT NULL,
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
    CONSTRAINT user_permissions_user_id_fk FOREIGN KEY (user_id) REFERENCES users(id),
    CONSTRAINT user_permissions_farm_id_fk FOREIGN KEY (farm_id) REFERENCES farms(id),
    CONSTRAINT user_permissions_role_id_fk FOREIGN KEY (role_id) REFERENCES roles(id),
    CONSTRAINT user_permissions_user_id_farm_id_role_id_uq UNIQUE (user_id, farm_id, role_id),
    CONSTRAINT user_permissions_user_id_role_id_uq UNIQUE (user_id, role_id)
);