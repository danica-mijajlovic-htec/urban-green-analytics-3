-- Which roles a user holds, and on which farm. One row per role and farm.
-- Admin: farm_id is NULL. Manager and operator: one row per farm.
-- A user can hold several roles. The API checks that admin rows have no farm,
-- that manager and operator rows have one, and that a user doesn't get the
-- same role on the same farm twice.
CREATE TABLE user_permissions (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id     bigint NOT NULL REFERENCES users (id),
    role_id     bigint NOT NULL REFERENCES roles (id),
    farm_id     bigint REFERENCES farms (id),
    created_at  bigint NOT NULL,
    updated_at  bigint NOT NULL,
    is_deleted  boolean NOT NULL DEFAULT false
);