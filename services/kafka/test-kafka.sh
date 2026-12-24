#!/bin/sh
# Integration check for the Kafka broker and sensor-readings topic.
# Run from the repository root: sh services/kafka/test-kafka.sh

set -eu

BOOTSTRAP="kafka:9092"
KAFKA_BIN="/opt/kafka/bin"
TEST_TOPIC="kafka-check-$$"
MESSAGE="kafka-integration-check-$$"

kafka_cli() {
    tool=$1
    shift
    docker compose exec -T kafka-streaming-broker "$KAFKA_BIN/$tool" \
        --bootstrap-server "$BOOTSTRAP" "$@"
}

cleanup() {
    kafka_cli kafka-topics.sh --delete --topic "$TEST_TOPIC" \
        >/dev/null 2>&1 || true
}

trap cleanup 0

echo "1/5 Checking that Kafka is responding..."
kafka_cli kafka-broker-api-versions.sh >/dev/null
echo "   OK: broker is responding."

echo "2/5 Checking sensor-readings topic..."
TOPIC_INFO=$(kafka_cli kafka-topics.sh --describe --topic sensor-readings)

printf '%s\n' "$TOPIC_INFO" | grep -q 'PartitionCount: 6'
printf '%s\n' "$TOPIC_INFO" | grep -q 'ReplicationFactor: 1'
echo "   OK: 6 partitions, replication factor 1."

echo "3/5 Checking topic retention and cleanup settings..."
TOPIC_CONFIG=$(kafka_cli kafka-configs.sh \
    --entity-type topics \
    --entity-name sensor-readings \
    --describe)

for setting in "cleanup.policy=delete" "retention.ms=-1" "retention.bytes=-1"; do
    printf '%s\n' "$TOPIC_CONFIG" | grep -Fq "$setting" || {
        echo "ERROR: missing topic setting: $setting"
        exit 1
    }
done
echo "   OK: topic settings are correct."

echo "4/5 Creating a temporary topic and sending a test message..."
kafka_cli kafka-topics.sh \
    --create \
    --topic "$TEST_TOPIC" \
    --partitions 1 \
    --replication-factor 1 \
    >/dev/null

printf '%s\n' "$MESSAGE" | docker compose exec -T kafka-streaming-broker \
    "$KAFKA_BIN/kafka-console-producer.sh" \
    --bootstrap-server "$BOOTSTRAP" \
    --topic "$TEST_TOPIC" \
    --producer-property acks=all \
    >/dev/null

echo "5/5 Reading the test message..."
RESULT=$(kafka_cli kafka-console-consumer.sh \
    --topic "$TEST_TOPIC" \
    --from-beginning \
    --max-messages 1 \
    --timeout-ms 10000 2>/dev/null)

[ "$RESULT" = "$MESSAGE" ] || {
    echo "ERROR: message could not be read correctly."
    exit 1
}

echo "   OK: test message was produced and consumed."
echo "SUCCESS: all Kafka checks passed."
