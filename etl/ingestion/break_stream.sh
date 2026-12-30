#!/usr/bin/env bash
# Break one service in the middle of a batch, then check that every
# message is in the lake exactly once.
#
#   bash etl/ingestion/break_stream.sh                 # everything
#   bash etl/ingestion/break_stream.sh kill kafka-broker
#
# Every round starts with an empty lake, so a lost message can't hide
# behind an older copy. It DELETES the sensor readings, the quarantine
# and the checkpoint in your local lake. They come back from the topic.
# It asks before the first round.
set -uo pipefail

STREAM=spark-sensor-stream
SERVICES="$STREAM spark-worker spark-master kafka-broker sensor-simulator"
CHECKPOINT=urban-green-control/checkpoints/sensor_readings/stream
FOLDERS="urban-green-lake/raw/kafka/sensor_readings
urban-green-lake/quarantine/kafka/sensor_readings
urban-green-control/checkpoints/sensor_readings
urban-green-control/staging/sensor_readings/raw
urban-green-control/staging/sensor_readings/quarantine"
DOWN_SECONDS=20
CATCH_UP_MINUTES=20
RESULTS=/tmp/break_stream

say() { echo "$(date +%T) $*"; }

# mc with the root key, because the job's own key may not delete.
lake() {
    docker compose exec -T minio-data-lake sh -c '
        export MC_CONFIG_DIR=/tmp/mc
        mc alias set lake http://localhost:9000 \
            "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" > /dev/null
        '"$1" 2> /dev/null
}

# The number of the last batch in a folder of the checkpoint, or -1.
last_batch() {
    lake "mc ls lake/$CHECKPOINT/$1/" |
        awk '{print $NF}' | grep -E '^[0-9]+$' | sort -n | tail -1 | grep . || echo -1
}

# How many messages the finished batches have read.
processed() {
    local batch
    batch=$(last_batch commits)
    [ "$batch" -ge 0 ] || { echo 0; return; }
    lake "mc cat lake/$CHECKPOINT/offsets/$batch" | tail -1 |
        grep -oE ':[0-9]+' | tr -d ':' | awk '{sum += $1} END {print sum + 0}'
}

# How many messages are on the topic.
sent() {
    docker compose exec -T kafka-broker /opt/kafka/bin/kafka-get-offsets.sh \
        --bootstrap-server kafka:9092 --topic sensor-readings 2> /dev/null |
        awk -F: '{sum += $3} END {print sum + 0}'
}

wait_for() { # minutes, what, command
    local end=$((SECONDS + $1 * 60))
    until eval "$3"; do
        [ $SECONDS -lt $end ] || { say "gave up waiting for $2"; return 1; }
        sleep 2
    done
}

in_a_batch() {
    DONE=$(last_batch commits)
    BATCH=$(last_batch offsets)
    [ "$DONE" -ge 1 ] && [ "$BATCH" -gt "$DONE" ]
}

prepare() {
    docker compose up -d > /dev/null 2>&1 || return 1
    docker compose stop "$STREAM" > /dev/null 2>&1
    docker compose restart spark-master spark-worker > /dev/null 2>&1
    for folder in $FOLDERS; do
        lake "mc rm --recursive --force lake/$folder/" > /dev/null
        [ -z "$(lake "mc ls --recursive lake/$folder/")" ] ||
            { say "could not empty $folder"; return 1; }
    done
    sleep 20
    docker start "$STREAM" > /dev/null
}

round() { # stop or kill, service
    say "$1 $2: empty lake, the stream starts from the beginning"
    prepare || return 1
    wait_for 10 "a batch to be in progress" in_a_batch || return 1
    sleep 3
    docker compose "$1" "$2" > /dev/null 2>&1 || return 1
    say "$1 $2: done during batch $BATCH, down for $DOWN_SECONDS seconds"
    sleep "$DOWN_SECONDS"
    docker start "$2" > /dev/null || return 1
    sleep 60
    wait_for 5 "Kafka" '[ "$(sent)" -gt 0 ]' || return 1
    TARGET=$(sent)
    say "$1 $2: running again, waiting for $TARGET messages"
    wait_for "$CATCH_UP_MINUTES" "the stream to catch up" \
        '[ "$(processed)" -ge "$TARGET" ]' || return 1
    say "$1 $2: caught up, comparing the topic with the lake"
    # Without a terminal, or timeout would leave it waiting for one.
    timeout 900 docker compose exec -T spark-master /opt/spark/bin/spark-submit \
        /opt/etl/ingestion/check_lake.py < /dev/null 2> "$RESULTS/$1-$2.err"
}

run() { # stop or kill, service
    BATCH=-
    local log="$RESULTS/$1-$2.log" result=ok
    round "$1" "$2" 2>&1 | tee "$log"
    [ "${PIPESTATUS[0]}" -eq 0 ] || { result=FAILED; FAILED=1; }
    number() { grep -F "$1:" "$log" | grep -oE '[0-9]+$' || echo -; }
    echo "| \`$1\` | \`$2\` | $(grep -oE 'during batch [0-9]+' "$log" |
        grep -oE '[0-9]+') | $(number 'readings in raw') |" \
        "$(number 'missing from the lake') | $(number 'in the lake twice') |" \
        "$(docker inspect -f '{{.RestartCount}}' "$STREAM") | $result |" \
        >> "$RESULTS/summary.md"
}

confirm() {
    echo "Before every round this DELETES from your local lake:"
    echo "$FOLDERS" | sed 's/^/  /'
    echo "The stream fills them again from the topic."
    read -r -p "Type yes to continue: " answer
    [ "$answer" = yes ] || { echo "Stopped, nothing was deleted."; exit 1; }
}

confirm
FAILED=0
mkdir -p "$RESULTS"
{
    echo "| How | Service | During batch | Readings | Missing | Twice | Restarts | Result |"
    echo "| --- | --- | --- | --- | --- | --- | --- | --- |"
} > "$RESULTS/summary.md"
if [ $# -eq 2 ]; then
    run "$1" "$2"
else
    for service in $SERVICES; do
        run stop "$service"
        run kill "$service"
    done
fi
echo
cat "$RESULTS/summary.md"
exit "$FAILED"
