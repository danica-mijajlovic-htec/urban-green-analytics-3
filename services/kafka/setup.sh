#!/bin/sh
# Creates the topic for the sensor-readings.
# Runs on every `docker compose up` and leaves an existing topic alone.
set -eu

/opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:9092 \
    --create --if-not-exists \
    --topic sensor-readings \
    --partitions 3 \
    --replication-factor 1 \
    --config retention.ms=-1 \
    --config retention.bytes=-1 \
    --config cleanup.policy=delete

/opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:9092 \
    --describe --topic sensor-readings