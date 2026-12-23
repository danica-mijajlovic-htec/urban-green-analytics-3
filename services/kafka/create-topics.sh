#!/bin/bash
# Creates the topic for the sensor readings. Runs on every
# `docker compose up` and leaves an existing topic alone.
set -eu

KAFKA=kafka:9092
TOPIC=sensor-readings

# retention -1 means no limit, so no reading is ever deleted.
/opt/kafka/bin/kafka-topics.sh --bootstrap-server "$KAFKA" \
    --create --if-not-exists --topic "$TOPIC" \
    --partitions 3 --replication-factor 1 \
    --config retention.ms=-1 --config retention.bytes=-1

/opt/kafka/bin/kafka-topics.sh --bootstrap-server "$KAFKA" \
    --describe --topic "$TOPIC"
