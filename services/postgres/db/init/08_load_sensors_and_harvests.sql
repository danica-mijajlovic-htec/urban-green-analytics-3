-- Stage 2c: sensors and harvests, which reference farms and crops from 07.
-- Harvest timestamps arrive as ISO 8601 in UTC and are stored as epoch seconds.
-- logged_at becomes created_at; updated_at is the migration time, like every other loaded row.

INSERT INTO sensors (farm_id, sensor_type_id, serial_number, created_at, updated_at)
SELECT fa.id,
       st.id,
       s.serial_number,
       staging.migrated_at(),
       staging.migrated_at()
FROM staging.sensors_export s
JOIN farms fa        ON fa.name = s.farm_name
JOIN sensor_types st ON st.name = s.sensor_type
ORDER BY s.serial_number;

INSERT INTO harvests (
    farm_id, crop_id, quality_grade_id, weight_kg,
    harvested_at, created_at, updated_at
)
SELECT fa.id,
       c.id,
       q.id,
       h.weight_kg::numeric,
       extract(epoch FROM h.harvested_at::timestamptz)::bigint,
       extract(epoch FROM h.logged_at::timestamptz)::bigint,
       staging.migrated_at()
FROM staging.harvests_export h
JOIN farms fa          ON fa.name = h.farm_name
JOIN crops c           ON c.name  = h.crop_name
JOIN quality_grades q  ON q.name  = h.quality_grade
ORDER BY h.harvested_at, h.logged_at, h.farm_name, h.crop_name;
