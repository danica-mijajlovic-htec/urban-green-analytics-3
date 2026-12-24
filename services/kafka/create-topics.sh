#!/bin/bash
set -euo pipefail

/opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:9092 --create --if-not-exists \
    --topic sensor-readings \
    --partitions 6 \
    --replication-factor 1 \
    --config retention.ms=-1 \
    --config retention.bytes=-1