# Kafka

Kafka holds the sensor readings between the simulator and the systems that read them.
Readers can fall behind, restart or start over without losing data.

## How Kafka works

- **Broker:** a Kafka server. It stores messages on disk and serves them. We run one.
- **Topic:** a named stream of messages. Reading a message does not delete it.
- **Partition:** a topic is split into append-only logs. Order is guaranteed only within one.
- **Offset:** the position of a message within its partition.
- **Key:** the producer hashes it to pick a partition. We use the serial number, so one
  sensor's readings stay in order. Adding partitions moves some keys.
- **Consumer group:** readers with the same `group.id` share the partitions, one reader per
  partition. The group commits its offsets and resumes from them. Groups are independent.
- **Replication:** each partition can be copied to several brokers. One copy is the leader,
  and an in-sync follower takes over if it fails. `acks=all` waits for the in-sync copies.
- **KRaft:** Kafka's own controllers keep the cluster metadata in a log agreed on with the
  Raft protocol. It replaced ZooKeeper, which was a separate system.
- **Retention:** Kafka deletes old data one segment at a time. By default, messages older
  than 7 days are removed.

## Setup

One node is both broker and controller. Settings are in `kafka.env`. With one broker,
nothing is replicated, so losing the volume loses the data, and Kafka's internal topics
use a replication factor of 1.

| Client | Address |
| --- | --- |
| Services in Compose | `kafka:9092` |
| Tools on your machine | `localhost:29092` |

Automatic topic creation is off. `create-topics.sh` runs on every start and leaves an
existing topic unchanged, so editing the script does not alter a topic that already exists.

## The `sensor-readings` topic

| Setting | Value | Reason |
| --- | --- | --- |
| Partitions | 6 | Allows 6 parallel readers in a group. Partitions cannot be removed. |
| Replication factor | 1 | There is only one broker. |
| `retention.ms` | -1 | The history must not expire. The message timestamp is the send time. |
| `retention.bytes` | -1 | No size limit either. |
| `cleanup.policy` | `delete` | `compact` would eventually keep only the latest reading per sensor. |

The history (about 1.45 million messages, 525 sensors) used 95 MB. The topic grows by
75,600 readings a day, so watch the disk usage.

## Reading messages

Run these from the repository root.

```bash
docker compose exec kafka-streaming-broker /opt/kafka/bin/kafka-console-consumer.sh \
  --bootstrap-server kafka:9092 --topic sensor-readings \
  --from-beginning --max-messages 5 \
  --formatter-property print.partition=true \
  --formatter-property print.offset=true \
  --formatter-property print.key=true

# End offset of each partition
docker compose exec kafka-streaming-broker /opt/kafka/bin/kafka-get-offsets.sh \
  --bootstrap-server kafka:9092 --topic sensor-readings

# Disk usage
docker compose exec kafka-streaming-broker sh -c 'du -shc /var/lib/kafka/data/sensor-readings-*'
```

## Starting again from an empty topic

```bash
docker compose stop simulator
docker compose exec kafka-streaming-broker /opt/kafka/bin/kafka-topics.sh \
  --bootstrap-server kafka:9092 --delete --topic sensor-readings
docker compose up kafka-setup
docker compose start simulator
```

The simulator then sends the history again. Any consumer that stored offsets for the old
topic has to be reset too.
