-- API users. Only a password hash is stored, never the plain-text password.
CREATE TABLE users (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email          varchar(254) NOT NULL UNIQUE,
    full_name      varchar(150) NOT NULL,
    role_id        bigint NOT NULL REFERENCES roles (id),
    password_hash  varchar(255) NOT NULL,
    created_at     bigint NOT NULL,
    updated_at     bigint NOT NULL,
    is_deleted     boolean NOT NULL DEFAULT false
);
