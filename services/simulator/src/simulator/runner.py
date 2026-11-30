"""Sends readings: whatever each sensor is missing, then live readings on the interval."""

import heapq
import itertools
import logging
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Protocol

from simulator.readings import Model, Reading
from simulator.sensors import Sensor
from simulator.timeline import ticks

log = logging.getLogger(__name__)


class Sink(Protocol):
    """Where readings go: Kafka when running, a list in the tests."""

    def send(self, reading: Reading) -> None: ...
    def flush(self) -> None: ...


class Runner:
    """Keeps track of each sensor's last reading and sends the ones after it."""

    def __init__(
        self,
        sensors: list[Sensor],
        model: Model,
        sink: Sink,
        interval_minutes: int,
        clock: Callable[[], float] = time.time,
    ):
        self.sensors = sensors
        self.model = model
        self.sink = sink
        self.interval = interval_minutes * 60
        self.clock = clock
        self.after: dict[str, int] = {}
        self.pending: list[tuple[int, int, Reading]] = []  # late readings: (due, order, reading)
        self.order = itertools.count()
        self.sent = 0

    def catch_up(
        self,
        latest: dict[str, int],
        history_start: int,
        stop: threading.Event | None = None,
    ) -> int:
        """Send every reading the sensors are missing, up to now. Returns how many were sent.

        `latest` holds the newest reading time already on the topic for each sensor. A sensor
        without one starts at `history_start`. Setting `stop` ends it early.
        """
        self.after = {
            s.serial_number: latest.get(s.serial_number, history_start) for s in self.sensors
        }
        before = self.sent
        self._emit(int(self.clock()), live=False, stop=stop)
        self.sink.flush()
        return self.sent - before

    def run(self, stop: threading.Event) -> None:
        """Send live readings until `stop` is set, then send any held back and flush."""
        while not stop.is_set():
            now = int(self.clock())
            self._emit(now, live=True)
            self._send_due(now)
            self.sink.flush()
            wake = (now // self.interval + 1) * self.interval
            if self.pending:
                wake = min(wake, self.pending[0][0])
            stop.wait(max(0.0, wake - self.clock()))
        if self.pending:
            log.info(f"sending {len(self.pending)} held-back readings before stopping")
        self._send_due(None)
        self.sink.flush()

    def _emit(self, now: int, live: bool, stop: threading.Event | None = None) -> None:
        """Generate every reading due up to `now`. Live readings may be held back as late."""
        if not self.after:
            return
        month = None
        for t in ticks(min(self.after.values()), now, self.interval):
            if stop is not None and stop.is_set():
                return
            for sensor in self.sensors:
                prev = self.after[sensor.serial_number]
                if prev >= t:
                    continue
                reading = self.model.reading(sensor, prev, t)
                delay = self.model.delay(sensor, t) if live else 0
                if delay:
                    heapq.heappush(self.pending, (t + delay, next(self.order), reading))
                else:
                    self._send(reading)
                self.after[sensor.serial_number] = t
            if not live and (stamp := datetime.fromtimestamp(t, UTC).strftime("%Y-%m")) != month:
                if month is not None:
                    log.info(f"history sent up to {stamp} ({self.sent} readings so far)")
                month = stamp

    def _send_due(self, now: int | None) -> None:
        """Send held-back readings that are due by `now`, or all of them when `now` is None."""
        while self.pending and (now is None or self.pending[0][0] <= now):
            self._send(heapq.heappop(self.pending)[2])

    def _send(self, reading: Reading) -> None:
        """Hand one reading to the sink and count it."""
        self.sink.send(reading)
        self.sent += 1
