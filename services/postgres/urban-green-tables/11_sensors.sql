CREATE TABLE sensors (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    farm_id BIGINT NOT NULL,
    sensor_type_id BIGINT NOT NULL,
    serial_number VARCHAR(50) NOT NULL UNIQUE,
    created_at BIGINT NOT NULL,
    updated_at BIGINT NOT NULL,
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
    CONSTRAINT sensors_farm_id_fk FOREIGN KEY (farm_id) REFERENCES farms(id),
    CONSTRAINT sensors_sensor_type_id_fk FOREIGN KEY (sensor_type_id) REFERENCES sensor_types(id)
);