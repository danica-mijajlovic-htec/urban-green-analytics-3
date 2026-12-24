#!/bin/sh

set -eu

exec /opt/kafka/bin/kafka-topics.sh \
    --bootstrap-server kafka:9092 \
    --create \
    --if-not-exists \
    --topic sensor-readings \
    --partitions 3 \
    --replication-factor 1 \
    --config retention.ms=-1 \
    --config retention.bytes=-1 \
    --config cleanup.policy=delete
