
CREATE TABLE users (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email         varchar(254) NOT NULL,
    full_name     varchar(150) NOT NULL,
    role_id       bigint       NOT NULL REFERENCES roles (id),
    password_hash varchar(255) NOT NULL,  -- hash only, the plain-text password is never stored
    created_at    bigint       NOT NULL DEFAULT epoch_now(),
    updated_at    bigint       NOT NULL DEFAULT epoch_now(),
    is_deleted    boolean      NOT NULL DEFAULT false,

    CONSTRAINT users_email_uq UNIQUE (email)

);

CREATE TABLE user_premissions (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id    bigint  NOT NULL REFERENCES users (id),
    role_id    bigint  NOT NULL REFERENCES roles (id),
    farm_id    bigint  REFERENCES farms (id),
    created_at bigint  NOT NULL DEFAULT epoch_now(),
    updated_at bigint  NOT NULL DEFAULT epoch_now(),
    is_deleted boolean NOT NULL DEFAULT false,

    CONSTRAINT user_premissions_user_id_uq UNIQUE (user_id, farm_id, role_id),
    CONSTRAINT user_premissions_user_id_role_id_uq UNIQUE (user_id, role_id)

);
