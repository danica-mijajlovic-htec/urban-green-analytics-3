
-- User tables. They reference roles (script 01) and farms (script 02).

CREATE TABLE users (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email         VARCHAR(254) NOT NULL UNIQUE,
    full_name     VARCHAR(150) NOT NULL,
    role_id       BIGINT       NOT NULL REFERENCES roles (id),
    password_hash VARCHAR(255) NOT NULL,  -- hash only, never the plain-text password
    created_at    BIGINT       NOT NULL,
    updated_at    BIGINT       NOT NULL,
    is_deleted    BOOLEAN      NOT NULL DEFAULT false
);

CREATE TABLE user_farms (
    --Admin: no rows. Operator: one row. Manager: one row per farm.
    -- Assigns one user to one farm (many-to-many).
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id     BIGINT  NOT NULL REFERENCES users(id),
    farm_id     BIGINT  NOT NULL REFERENCES farms(id),
    created_at  BIGINT  NOT NULL,
    updated_at  BIGINT  NOT NULL,
    is_deleted  BOOLEAN NOT NULL DEFAULT false,
    CONSTRAINT  user_farms_user_id_farm_id_key UNIQUE (user_id, farm_id)
);