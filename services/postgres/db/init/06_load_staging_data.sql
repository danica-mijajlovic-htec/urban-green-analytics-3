-- /data is the data/ folder, mounted read-only in docker-compose.yaml

COPY staging_reference_values FROM '/data/reference_values.csv' WITH (FORMAT csv, HEADER MATCH);
COPY staging_crops FROM '/data/crops_export.csv' WITH (FORMAT csv, HEADER MATCH);
COPY staging_farms FROM '/data/farms_export.csv' WITH (FORMAT csv, HEADER MATCH);
COPY staging_harvests FROM '/data/harvests_export.csv' WITH (FORMAT csv, HEADER MATCH);
COPY staging_sensors FROM '/data/sensors_export.csv' WITH (FORMAT csv, HEADER MATCH);