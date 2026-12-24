# Kafka

Kafka holds the readings of the sensors between the moment they are sent and the moment they
are stored in the data lake. The simulator writes to it, the streaming job reads from it. If the
streaming job stops for an hour, the readings wait here and nothing is lost.

## How Kafka works

Think of Kafka as a set of notebooks. New lines are only added at the end, nobody changes or
removes a line, and every reader reads at its own pace.

**Broker.** A server that stores the notebooks and answers the programs that write and read.
We run one.

**Topic.** A named notebook for one kind of message. Ours is `sensor-readings`. Reading a message
does not remove it, so many programs can read the same topic.

**Partition.** A topic is split into partitions, which are separate notebooks. They let several
readers work at the same time. The order of messages is kept inside one partition, not between
partitions.

**Offset.** The number of a message in its partition: 0, 1, 2 and so on. It never changes. A
reader remembers the offset it has reached, like a bookmark, and continues from there after a
restart.

**Key.** Decides which partition a message goes to. The same key always goes to the same
partition. Our key is the serial number of the sensor, so all readings of one sensor are in one
partition, in the order they were sent.

**Consumer group.** Readers that share the work. Each partition is read by one member of the
group, so with three partitions at most three members have something to do. Another group reads
the same topic from its own bookmarks and does not disturb the first one.

A reader that stops after handling a message, but before it saves its bookmark, gets that
message again. That is why every reading has an `event_id`, by which a repeated one can be
recognised.

**Replication.** Copies of a partition on other brokers. One copy is the leader, which takes the
writes, and the others follow it. If a broker is lost, another copy takes over. In production
three copies are usual. We have one broker, so there is one copy, and losing its volume means
losing the messages.

**KRaft.** Somebody has to keep track of which topics exist and which broker leads which
partition. This used to be the job of ZooKeeper, a separate system. With KRaft, Kafka does it
itself: the controller keeps this information. Our single server is both broker and controller.

## Starting it

```
docker compose up -d
```

| Service | What it does |
| --- | --- |
| `kafka-message-broker` | The server, with the settings from `server.properties`. Its messages are in the `kafka-message-broker_data` volume, so they survive `docker compose down`. |
| `kafka-message-broker-setup` | Waits until Kafka is healthy, runs `create-topics.sh` and exits. It leaves an existing topic alone. |
| `simulator` | Sends the history and then live readings. See `services/simulator/README.md`. |

`docker compose down -v` deletes the volume and all messages.

## Addresses

| From | Address |
| --- | --- |
| A service in Compose | `kafka:9092` |
| A tool on your machine | `localhost:9094` |

There are two because a client uses its first connection only to ask Kafka for an address, and
then connects to the address it gets. `kafka` means nothing on your machine, and `localhost`
inside a container is the container itself. If Kafka gives out the wrong address, the client
connects and then hangs. The addresses are in `advertised.listeners`.

The service is called `kafka-message-broker`. `kafka` is a second name for it on the
network of Compose, a network alias, so that the address stays short.

Port 9093 is used by Kafka itself and is not published.

## The topic and its settings

| Setting | Value | Why |
| --- | --- | --- |
| Partitions | 3 | See below |
| Copies | 1 | There is one broker |
| `retention.ms` | -1 | Never delete a message because of its age |
| `retention.bytes` | -1 | Never delete a message because of the size of the topic |

**Partitions.** 525 sensors send 75,600 readings a day, which is less than one a second, so one
partition would be fast enough. Three let up to three readers share the work, which helps when
the whole history has to be read again. The number can be raised later but never lowered, and
raising it moves some sensors to another partition, which breaks their order. That is why we
chose a few more than we need today. We considered 12, but that would only add files.

The partitions are not equally full, because the key decides where a sensor goes.

**Retention.** By default Kafka deletes messages seven days after they were sent. The simulator
sends the whole history on the first day, so a week later all of it would be gone.

**No automatic topics.** `auto.create.topics.enable` is off. Otherwise a typo in a name would
quietly create a new topic.

**Internal topics.** Kafka keeps its own topics, for example for the bookmarks of the readers,
and expects three copies of them. With one broker they are set to one.

**Disk.** After the history, the topic held 1,454,775 messages in about 95 MB. Nothing is ever
deleted, so it keeps growing with every live reading.

## Reading messages

The first five messages, with their partition, offset and key:

```
docker compose exec kafka-message-broker /opt/kafka/bin/kafka-console-consumer.sh \
  --bootstrap-server kafka:9092 --topic sensor-readings \
  --from-beginning --max-messages 5 \
  --formatter-property print.partition=true \
  --formatter-property print.offset=true \
  --formatter-property print.key=true
```

New messages as they arrive, until you press Ctrl+C. Live readings come every 10 minutes:

```
docker compose exec kafka-message-broker /opt/kafka/bin/kafka-console-consumer.sh \
  --bootstrap-server kafka:9092 --topic sensor-readings
```

The next offset of each partition, which here is also the number of messages in it:

```
docker compose exec kafka-message-broker /opt/kafka/bin/kafka-get-offsets.sh \
  --bootstrap-server kafka:9092 --topic sensor-readings
```

The settings of the topic:

```
docker compose exec kafka-message-broker /opt/kafka/bin/kafka-topics.sh \
  --bootstrap-server kafka:9092 --describe --topic sensor-readings
```

## Starting again from an empty topic

This deletes every message. The simulator then sends the whole history again.

```
docker compose stop simulator
docker compose exec kafka-message-broker /opt/kafka/bin/kafka-topics.sh \
  --bootstrap-server kafka:9092 --delete --topic sensor-readings
docker compose up -d kafka-message-broker-setup
docker compose up -d simulator
```

A change of the partitions or the retention in `create-topics.sh` applies only to a new topic,
so it needs these steps too.
