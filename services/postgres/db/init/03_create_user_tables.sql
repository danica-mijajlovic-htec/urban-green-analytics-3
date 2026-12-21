
-- User tables. They reference roles (script 01) and farms (script 02).

CREATE TABLE users (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email         VARCHAR(254) NOT NULL UNIQUE,
    full_name     VARCHAR(150) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    created_at    BIGINT       NOT NULL,
    updated_at    BIGINT       NOT NULL,
    is_deleted    BOOLEAN      NOT NULL DEFAULT false,

    CONSTRAINT ck_users_email_normalized
        CHECK (email = LOWER(TRIM(email)))
);

CREATE TABLE user_permissions (
    -- Gives a user a role on a farm.
    -- admin: one row, no farm. operator: one row. manager: one row per farm.
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id     BIGINT  NOT NULL REFERENCES users(id),
    farm_id     BIGINT  REFERENCES farms(id), -- NULL for admin
    role_id     BIGINT  NOT NULL REFERENCES roles(id),
    created_at  BIGINT  NOT NULL,
    updated_at  BIGINT  NOT NULL,
    is_deleted  BOOLEAN NOT NULL DEFAULT false
);