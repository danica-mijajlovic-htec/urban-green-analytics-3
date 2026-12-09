-- Which farms a user can access. Admin: no rows. Operator: one row.
-- Manager: one row per farm they oversee.
CREATE TABLE user_farms (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id     bigint NOT NULL REFERENCES users (id),
    farm_id     bigint NOT NULL REFERENCES farms (id),
    created_at  bigint NOT NULL,
    updated_at  bigint NOT NULL,
    is_deleted  boolean NOT NULL DEFAULT false,
    CONSTRAINT user_farms_user_farm_key UNIQUE (user_id, farm_id)
);
