"""The Kafka side: waiting for the topic, finding where each sensor left off, and sending."""

import json
import logging
import threading
import time

from confluent_kafka import Consumer, KafkaError, KafkaException, Producer, TopicPartition
from confluent_kafka.admin import AdminClient

from simulator.readings import Reading

log = logging.getLogger(__name__)

RESUME_TIMEOUT = 120  # seconds to read the end of the topic before giving up


class KafkaSink:
    """Sends readings keyed by serial number, so each sensor's readings stay in order."""

    def __init__(self, servers: str, topic: str):
        self.topic = topic
        self.errors: list[str] = []
        # Idempotence makes a retried send land once. The message timestamp stays the send
        # time: setting it to recorded_at would let retention delete the history on arrival.
        self.producer = Producer(
            {
                "bootstrap.servers": servers,
                "enable.idempotence": True,
                "acks": "all",
                "linger.ms": 50,
                "compression.type": "lz4",
            }
        )

    def send(self, reading: Reading) -> None:
        """Queue a reading for sending, and raise if an earlier one was refused."""
        while True:
            try:
                self.producer.produce(
                    self.topic,
                    key=reading.key(),
                    value=reading.payload(),
                    on_delivery=self._delivered,
                )
                break
            except BufferError:
                # The local queue is full, which happens during the backfill. Let it drain.
                self.producer.poll(0.5)
        self.producer.poll(0)
        self._raise_errors()

    def flush(self) -> None:
        """Block until Kafka has acknowledged every queued reading."""
        while self.producer.flush(10) > 0:
            log.info("waiting for Kafka to acknowledge readings")
        self._raise_errors()

    def _delivered(self, err: KafkaError | None, _msg: object) -> None:
        """Delivery callback: remember failures so the next send or flush raises."""
        if err is not None:
            self.errors.append(str(err))

    def _raise_errors(self) -> None:
        """Stop the simulator on the first refused reading rather than lose it quietly."""
        if self.errors:
            raise KafkaException(f"Kafka didn't accept a reading: {self.errors[0]}")


def wait_for_topic(servers: str, topic: str, stop: threading.Event) -> bool:
    """Wait until Kafka is reachable and the topic exists. False if stopped first."""
    admin = AdminClient({"bootstrap.servers": servers})
    delay = 2.0
    while not stop.is_set():
        try:
            # Listing every topic, not just ours, so the broker never creates it on request.
            found = admin.list_topics(timeout=10).topics.get(topic)
            if found is not None and found.error is None and found.partitions:
                return True
            log.info(f"topic {topic} doesn't exist yet, waiting for it to be created")
        except KafkaException as e:
            log.info(f"can't reach Kafka at {servers} yet: {e}")
        stop.wait(delay)
        delay = min(delay * 2, 30.0)
    return False


def latest_readings(servers: str, topic: str, depth: int) -> dict[str, int]:
    """The newest recorded_at on the topic for each serial number.

    Reads only the last `depth` messages of each partition, which holds several rounds of
    readings for every sensor. Messages that aren't readings are skipped.
    """
    consumer = Consumer(
        {
            "bootstrap.servers": servers,
            "group.id": "urban-green-simulator-resume",
            "enable.auto.commit": False,
            "enable.partition.eof": True,
        }
    )
    try:
        partitions = consumer.list_topics(topic, timeout=10).topics[topic].partitions
        assignments, remaining = [], set()
        for p in partitions:
            low, high = consumer.get_watermark_offsets(TopicPartition(topic, p), timeout=10)
            if high > low:
                assignments.append(TopicPartition(topic, p, max(low, high - depth)))
                remaining.add(p)
        latest: dict[str, int] = {}
        if not assignments:
            return latest
        consumer.assign(assignments)
        deadline = time.monotonic() + RESUME_TIMEOUT
        while remaining:
            if time.monotonic() > deadline:
                raise KafkaException("Timed out reading the end of the topic to resume from.")
            msg = consumer.poll(1.0)
            if msg is None:
                continue
            if msg.error():
                if msg.error().code() == KafkaError._PARTITION_EOF:
                    remaining.discard(msg.partition())
                    continue
                raise KafkaException(msg.error())
            try:
                data = json.loads(msg.value())
                serial, at = data["serial_number"], int(data["recorded_at"])
            except (ValueError, KeyError, TypeError):
                continue
            latest[serial] = max(at, latest.get(serial, at))
        return latest
    finally:
        consumer.close()
