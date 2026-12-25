# Kafka

Kafka receives the sensor readings and keeps them until other programs read them. If a reader stops,
the readings wait, and it continues where it left off.

## How Kafka works

- **Broker:** the Kafka server that receives and stores messages. We run one.
- **Topic:** a named stream of messages. All sensor readings go to `sensor-readings`.
- **Partition:** a part of a topic. We split `sensor-readings` into 3, so that up to three readers can
  work in parallel. New messages are added at the end, and they stay in order inside one partition,
  but not across all three.
- **Offset:** the number of a message inside its partition. A reader remembers the last offset it
  processed, so after a restart it knows where to continue. Reading a message doesn't remove it.
- **Key:** decides which partition a message goes to. Our key is the sensor's serial number, so all
  readings of one sensor are in the same partition and stay in order.
- **Consumer group:** readers that share the work. Each partition is read by one member of the group,
  so with 3 partitions a fourth member would have nothing to do. Another group reads the same messages
  independently.
- **Replication:** copies of a partition on other brokers, so that data survives when one fails. With
  one broker there is nowhere to put a copy, so our replication factor is 1.
- **KRaft:** Kafka keeps track of its own topics and brokers. Before, it needed a separate system,
  ZooKeeper. Our single process is both the broker and the controller that does this.

## Files

| File | What it does |
|---|---|
| `server.properties` | Settings of the broker |
| `setup.sh` | Creates the `sensor-readings` topic |

## Start it

From the repository root:

```bash
docker compose up -d --build
docker compose ps -a kafka-broker kafka-broker-setup sensor-simulator
```

`kafka-broker` should be `healthy` and `kafka-broker-setup` should be `Exited (0)`. The setup runs on
every start and leaves an existing topic alone.

| Who connects | Address |
|---|---|
| Services in Compose | `kafka:9092` |
| Tools on your machine | `localhost:29092` |

There are two addresses because Kafka tells each client where to connect. The name `kafka` exists only
inside Docker, so a tool on your machine needs an address of its own.

Messages are kept in the `kafka-broker_data` volume and survive `docker compose down`.
`docker compose down -v` deletes them, together with the data of all other services.

## The topic

| Setting | Value | Why |
|---|---|---|
| Partitions | 3 | See below |
| Replication factor | 1 | There is only one broker |
| `retention.ms` | -1 | Kafka deletes messages after a week by default. The history would be lost |
| `retention.bytes` | -1 | No reading is deleted because the topic is too big |
| `cleanup.policy` | `delete` | Compaction would keep only the newest reading of each sensor |

**Why 3 partitions.** 525 sensors every 10 minutes is less than one message per second, so one
partition could handle the load. Three let up to three readers work at the same time, which helps when
the whole history has to be read. Partitions can be added later but not removed, and adding them moves
some sensors to another partition, which breaks their order. That's why we start with more than one.

**What it costs to keep everything.** After the first start the topic had 1.46 million messages and
took 95 MB. Live readings add at least 5 MB a day, or about 2 GB a year.

Kafka doesn't create topics on its own (`auto.create.topics.enable=false`), so a typo in a topic name
is an error and not a new topic.

## Read messages

The first five messages:

```bash
docker compose exec kafka-broker /opt/kafka/bin/kafka-console-consumer.sh \
  --bootstrap-server kafka:9092 --topic sensor-readings --from-beginning --max-messages 5
```

New messages as they arrive (stop with Ctrl+C):

```bash
docker compose exec kafka-broker /opt/kafka/bin/kafka-console-consumer.sh \
  --bootstrap-server kafka:9092 --topic sensor-readings
```

How many messages each partition has received:

```bash
docker compose exec kafka-broker /opt/kafka/bin/kafka-get-offsets.sh \
  --bootstrap-server kafka:9092 --topic sensor-readings
```

## Start again from an empty topic

This deletes all readings. The simulator then sends the whole history again.

```bash
docker compose stop sensor-simulator
docker compose exec kafka-broker /opt/kafka/bin/kafka-topics.sh \
  --bootstrap-server kafka:9092 --delete --topic sensor-readings
docker compose up -d
```

## Check the settings

Kafka ignores a setting name it doesn't know, without an error. To see the values it really uses:

```bash
docker compose exec kafka-broker /opt/kafka/bin/kafka-configs.sh --bootstrap-server kafka:9092 \
  --entity-type brokers --entity-name 1 --describe --all | grep STATIC_BROKER_CONFIG
```