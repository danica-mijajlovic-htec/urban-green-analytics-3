#!/bin/sh
# Creates the platform's Kafka topics. Safe to run on every start:
# an existing topic is left exactly as it is.
set -eu

/opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:9092 \
  --create --if-not-exists \
  --topic sensor-readings \
  --partitions 6 \
  --replication-factor 1 \
  --config cleanup.policy=delete \
  --config retention.ms=-1 \
  --config retention.bytes=-1

/opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:9092 \
  --describe --topic sensor-readings
