# Kafka

Carries the sensor readings from the simulator to the services that process them.

## Start

```bash
docker compose up -d
```

`kafka-event-broker` should be `healthy` and `kafka-event-broker-setup` should exit with code 0.
Containers connect to `kafka:9092`, tools on your machine to `localhost:29092`
(`KAFKA_HOST_PORT`). There is no password or encryption, so the port only accepts local
connections.

## How Kafka works

- **Broker:** a Kafka server. It stores messages and hands them to readers. We run one.
- **Topic:** a named stream of messages, here `sensor-readings`.
- **Partition:** a topic is split into partitions. Order is kept inside a partition, not across
  the whole topic.
- **Offset:** a message's position number in its partition. Reading doesn't remove a message, so
  a reader can go back to an earlier offset.
- **Key:** decides the partition. Our key is the sensor's serial number, so one sensor's
  readings stay in order.
- **Consumer group:** readers that share the work. Each partition goes to one reader in the
  group. Another group gets all the messages again, with its own offsets.
- **Replication:** copies of a partition on several brokers, so one failing broker loses
  nothing. With one broker there is only one copy.
- **KRaft:** Kafka manages its own cluster information. It replaced ZooKeeper, a separate
  system that had to run next to Kafka.

## The topic

`create-topics.sh` creates it on startup and leaves an existing topic unchanged. Kafka doesn't
create topics on its own.

| Setting | Value | Reason |
| --- | --- | --- |
| Partitions | 6 | Up to 6 readers can work in parallel and 6 splits evenly between 2 or 3. Partitions can't be removed and adding them moves some sensors to another partition. |
| Replication factor | 1 | There is only one broker. |
| `retention.ms` | -1 | No reading is deleted because of its age. The default is 7 days. |
| `retention.bytes` | -1 | No reading is deleted because of the topic's size. |

The history of about 1.46 million readings took 97 MB of disk. The topic keeps growing by
75,600 live readings a day.

## Read messages

```bash
docker compose exec kafka-event-broker /opt/kafka/bin/kafka-console-consumer.sh \
  --bootstrap-server kafka:9092 --topic sensor-readings --from-beginning --max-messages 5 \
  --formatter-property print.key=true --formatter-property print.partition=true
```

## Start again from an empty topic

This deletes every message. The simulator then sends the history again.

```bash
docker compose stop sensor-simulator
docker compose exec kafka-event-broker /opt/kafka/bin/kafka-topics.sh \
  --bootstrap-server kafka:9092 --delete --topic sensor-readings
docker compose up kafka-event-broker-setup
docker compose start sensor-simulator
```
