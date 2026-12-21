
-- User tables. They reference roles (script 01) and farms (script 02).

CREATE TABLE users (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email         VARCHAR(254) NOT NULL UNIQUE
                  -- Emails are compared in lower case, so they are stored that way.
                  CONSTRAINT users_email_lowercase CHECK (email = lower(email)),
    full_name     VARCHAR(150) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,  -- hash only, never the plain-text password
    created_at    BIGINT       NOT NULL,
    updated_at    BIGINT       NOT NULL,
    is_deleted    BOOLEAN      NOT NULL DEFAULT false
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