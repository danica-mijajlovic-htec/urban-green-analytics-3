# Kafka event broker

Kafka stores sensor readings produced by the simulator and makes them
available to downstream consumers, including the streaming pipeline.

Unlike a queue that removes a message after delivery, Kafka retains
records independently of whether consumers have read them. Consumers
can fall behind, restart or replay previously processed readings.

## How Kafka works

- **Broker:** A Kafka server that receives, stores and serves records.
  Multiple brokers can work together as a cluster.
- **Topic:** A named stream of related records. Sensor readings are
  published to the `sensor-readings` topic.
- **Partition:** An append-only sequence of records within a topic.
  Partitions allow producers and consumers to work in parallel. Kafka
  preserves append order within a partition, not across the entire topic.
- **Offset:** The position of a record within a partition. A consumer
  can save its progress and resume reading from that position.
- **Message key:** Determines partition assignment when the producer
  uses key-based partitioning. The simulator uses the sensor serial
  number as the key, keeping readings from the same sensor in one
  partition. This preserves arrival order, not necessarily the order
  of the readings' `recorded_at` timestamps.
- **Consumer group:** A set of consumers that share the work of reading
  a topic. Within a group, each partition is assigned to at most one
  consumer at a time. Different groups can read the same records
  independently.
- **Replication:** Kafka can maintain copies of a partition on multiple
  brokers. The leader handles writes, while followers replicate its
  log. An eligible replica can become the leader if the current leader
  fails.
- **KRaft:** Kafka's built-in metadata management and consensus
  mechanism, based on Raft. It replaces the external ZooKeeper
  dependency used by older Kafka deployments.

## Broker configuration

The service uses Apache Kafka 4.4.0 with a single node acting as both
broker and controller.

This combined KRaft configuration keeps the local development
environment simple and avoids running additional infrastructure.

There is no broker or controller redundancy. If the node becomes
unavailable, Kafka becomes unavailable until it recovers. A production
deployment would require multiple brokers, replicated partitions and
a redundant controller quorum.

The internal consumer-offset and transaction-state topics use a
replication factor of one, and the transaction-state minimum number
of in-sync replicas is one. Their defaults are intended for
multi-broker deployments.

Automatic topic creation is disabled so that applications cannot
accidentally create topics with unintended settings.

## Listeners

| Listener | Address | Purpose |
| --- | --- | --- |
| INTERNAL | `kafka:9092` | Clients inside Docker Compose |
| EXTERNAL | `localhost:29092` | Clients on the host machine |
| CONTROLLER | `kafka:9093` | KRaft controller communication |

The broker service is named `kafka-event-broker` and has the network
alias `kafka`.

Listeners define where Kafka accepts connections. Advertised listeners
define the addresses returned to clients in broker metadata.

Separate internal and external listeners are needed because Docker
services and host applications resolve addresses differently.

The external port can be changed through `KAFKA_EXTERNAL_PORT` in
`.env`. It is published only on the host's loopback interface.

The listeners use PLAINTEXT without authentication or encryption.
This configuration is intended for local development.

## Topic configuration

The `kafka-topic-setup` service creates the `sensor-readings` topic
after the broker becomes healthy.

The setup uses `--if-not-exists`, so running it repeatedly does not
delete, recreate or modify an existing topic.

| Setting | Value |
| --- | --- |
| Partitions | 3 |
| Replication factor | 1 |
| `retention.ms` | -1 |
| `retention.bytes` | -1 |
| `cleanup.policy` | delete |

### Partition count

The simulator represents 525 sensors, each producing a reading every
10 minutes during live operation. This corresponds to approximately
75,600 readings per day, or 0.875 readings per second on average.

Three partitions provide sufficient capacity for this workload and
allow up to three consumers in the same consumer group to read the
topic in parallel.

To evaluate the choice, local producer benchmarks were run against
separate topics with one, three and six partitions.

Each producer benchmark sent 300,000 synthetic records of 150 bytes.
Two runs were performed in opposite partition-count order, using LZ4
compression, idempotence, `acks=all` and unrestricted throughput.

The consumer benchmark read 600,000 records using a single consumer.

| Partitions | Mean producer records/s | Consumer records/s |
| --- | ---: | ---: |
| 1 | 179,279 | 155,481 |
| 3 | 260,618 | 156,945 |
| 6 | 252,940 | 161,074 |

Three partitions achieved the highest producer throughput in both
runs and provided consumer throughput comparable to six partitions,
while requiring fewer partition resources.

These measurements are local and synthetic. They are not production
capacity estimates and do not measure the future Spark streaming job.

Partitions can be added later but cannot be removed without
recreating the topic. Increasing the partition count can also change
the partition assignment of existing sensor keys.

### Retention

Kafka's default time-based retention is seven days.

The project requires the full sensor history to remain available for
reprocessing, so both time-based and size-based retention limits
are disabled.

The cleanup policy is `delete` rather than `compact`. Compaction would
eventually discard older readings with the same sensor key, which
would destroy the historical series.

With both retention limits disabled, ordinary retention cleanup does
not remove readings because of their age or accumulated log size.

Unlimited retention does not mean unlimited storage. The initial
backfill of approximately 1.46 million readings occupied about
95 MiB on disk in the local environment.

At the current sensor count and reading frequency, storage growth is
roughly estimated at 1.8 GiB per year, assuming similar compression
and record sizes.

Available disk space must be monitored. Kafka cannot continue
reliably accepting records indefinitely if its storage becomes full.

## Starting Kafka and the simulator

From the repository root:

```sh
docker compose up -d
docker compose ps -a
```

The broker should become healthy, the topic setup should exit with
status code zero, and the simulator should remain running.

Follow the simulator's progress:

```sh
docker compose logs -f simulator
```

On an empty topic, the simulator publishes its historical readings
before switching to live operation. When readings already exist,
it resumes from the recorded progress of the sensors.

## Inspecting the topic

Check the partition count, replication factor and topic configuration:

```sh
docker compose exec kafka-event-broker \
    /opt/kafka/bin/kafka-topics.sh \
    --bootstrap-server kafka:9092 \
    --describe \
    --topic sensor-readings
```

Inspect retention settings:

```sh
docker compose exec kafka-event-broker \
    /opt/kafka/bin/kafka-configs.sh \
    --bootstrap-server kafka:9092 \
    --entity-type topics \
    --entity-name sensor-readings \
    --describe
```

Inspect the KRaft metadata quorum:

```sh
docker compose exec kafka-event-broker \
    /opt/kafka/bin/kafka-metadata-quorum.sh \
    --bootstrap-server kafka:9092 \
    describe --status
```

## Reading messages

Read five records from the beginning of the topic, including their
keys, partitions, offsets and Kafka timestamps:

```sh
docker compose exec kafka-event-broker \
    /opt/kafka/bin/kafka-console-consumer.sh \
    --bootstrap-server kafka:9092 \
    --topic sensor-readings \
    --from-beginning \
    --max-messages 5 \
    --formatter-property print.key=true \
    --formatter-property print.partition=true \
    --formatter-property print.offset=true \
    --formatter-property print.timestamp=true
```

The message value contains a JSON object with `event_id`,
`serial_number`, `recorded_at` and `value`.

The `recorded_at` field is the sensor reading time in Unix seconds.
The Kafka record timestamp is separate and is expressed in
milliseconds.

To inspect the end offset of each partition:

```sh
docker compose exec kafka-event-broker \
    /opt/kafka/bin/kafka-get-offsets.sh \
    --bootstrap-server kafka:9092 \
    --topic sensor-readings \
    --time -1
```

To inspect disk usage:

```sh
docker compose exec kafka-event-broker sh -c \
    'du -sh /opt/kafka/data/sensor-readings-*'

docker compose exec kafka-event-broker \
    df -h /opt/kafka/data
```

## Persistence and restart verification

Kafka stores partition logs and metadata in the named Docker volume
`kafka-event-broker_data`, mounted at `/opt/kafka/data`.

A normal `docker compose down` removes containers but preserves
named volumes.

Local verification confirmed that:

- All partition end offsets remained unchanged after stopping the
  simulator and recreating the broker.
- The first historical record remained readable after recreation.
- The restarted simulator resumed instead of replaying the entire
  history.
- A scan of 1,464,750 records found no duplicate event IDs, duplicate
  sensor/timestamp pairs, missing readings or invalid message keys.
- All 525 expected sensors were present.

These results demonstrate persistence and correct resumption in the
tested graceful restart scenario. They do not establish fault
tolerance against disk failure or every possible abrupt crash.

## Starting again from an empty topic

**Warning:** This procedure permanently deletes all records in
`sensor-readings`.

Stop the simulator and any downstream consumers before resetting
the topic:

```sh
docker compose stop -t 120 simulator
```

Delete only the sensor readings topic:

```sh
docker compose exec kafka-event-broker \
    /opt/kafka/bin/kafka-topics.sh \
    --bootstrap-server kafka:9092 \
    --delete \
    --topic sensor-readings
```

Confirm that the topic no longer appears in the topic list before
recreating it:

```sh
docker compose exec kafka-event-broker \
    /opt/kafka/bin/kafka-topics.sh \
    --bootstrap-server kafka:9092 \
    --list
```

Run the setup again:

```sh
docker compose run --rm --no-deps kafka-topic-setup
```

Restart the simulator:

```sh
docker compose up -d simulator
docker compose logs -f simulator
```

The simulator detects the empty topic and publishes the full history
again.

Downstream consumers with saved offsets or checkpoints may also
require a deliberate reset before reprocessing the recreated topic.

Do not use `docker compose down -v` to reset Kafka alone, because it
also removes the named volumes belonging to PostgreSQL and MinIO.
