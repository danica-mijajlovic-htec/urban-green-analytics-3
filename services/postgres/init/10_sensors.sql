-- Sensors installed on a farm. The serial number is printed on the device.
CREATE TABLE sensors (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    farm_id         bigint NOT NULL REFERENCES farms (id),
    sensor_type_id  bigint NOT NULL REFERENCES sensor_types (id),
    serial_number   varchar(50) NOT NULL UNIQUE,
    created_at      bigint NOT NULL,
    updated_at      bigint NOT NULL,
    is_deleted      boolean NOT NULL DEFAULT false
);
