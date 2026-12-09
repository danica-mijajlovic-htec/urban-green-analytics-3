# Operational database: Postgres 18 with the schema scripts built into the image.
# The scripts run on the first start, when the data volume is empty.
FROM postgres:18
COPY init/ /docker-entrypoint-initdb.d/
