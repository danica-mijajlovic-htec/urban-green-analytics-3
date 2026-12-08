CREATE TABLE users (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email VARCHAR(254) NOT NULL UNIQUE,
    full_name VARCHAR(150) NOT NULL,
    role_id BIGINT NOT NULL,
    password_hash VARCHAR(255) NOT NULL,      --Hash only, the plain-text password is never stored
    created_at BIGINT NOT NULL,
    updated_at BIGINT NOT NULL,
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE, 
    CONSTRAINT users_role_id_fk FOREIGN KEY (role_id) REFERENCES roles(id)
);