import threading
from collections import Counter

import pytest

from simulator.readings import DAY, Model, Reading
from simulator.runner import Runner
from simulator.sensors import Sensor
from simulator.timeline import ticks

NOW = 1_719_835_200  # 2024-07-01 12:00 UTC
START = NOW - 12 * 3600 - 9 * DAY  # midnight, nine and a half days earlier


class ListSink:
    """Collects readings instead of sending them to Kafka."""

    def __init__(self):
        self.readings: list[Reading] = []

    def send(self, reading: Reading) -> None:
        self.readings.append(reading)

    def flush(self) -> None:
        pass


class Clock:
    """A clock the test moves forward by hand."""

    def __init__(self, now: int):
        self.now = now

    def __call__(self) -> float:
        return self.now


class Steps(threading.Event):
    """A stop event whose waits move the clock forward, and which stops after `steps` waits."""

    def __init__(self, clock: Clock, steps: int):
        super().__init__()
        self.clock, self.steps = clock, steps

    def wait(self, timeout: float | None = None) -> bool:
        self.clock.now += int(timeout or 0)
        self.steps -= 1
        if self.steps <= 0:
            self.set()
        return self.is_set()


def runner(sensors: list[Sensor], model: Model, clock: Clock) -> tuple[Runner, ListSink]:
    """A runner on a list sink with a 10-minute interval."""
    sink = ListSink()
    return Runner(sensors, model, sink, interval_minutes=10, clock=clock), sink


def test_first_run_sends_the_whole_history_once(sensors: list[Sensor]):
    run, sink = runner(sensors, Model(1), Clock(NOW))
    sent = run.catch_up({}, START)

    expected = list(ticks(START, NOW, 600))
    assert sent == len(sink.readings) == len(sensors) * len(expected)
    per_sensor = Counter(r.serial_number for r in sink.readings)
    assert set(per_sensor.values()) == {len(expected)}
    assert len({r.event_id for r in sink.readings}) == sent


def test_history_adds_up_to_the_usage_over_the_whole_span(sensors: list[Sensor]):
    model = Model(1)
    run, sink = runner(sensors, model, Clock(NOW))
    run.catch_up({}, START)
    energy = next(s for s in sensors if s.type.name == "Energy Usage")
    total = sum(r.value for r in sink.readings if r.serial_number == energy.serial_number)
    assert total == pytest.approx(model.reading(energy, START, NOW).value, rel=1e-4)


def test_resume_sends_only_what_each_sensor_is_missing(sensors: list[Sensor]):
    latest = {s.serial_number: NOW for s in sensors}
    behind = sensors[0].serial_number
    latest[behind] = NOW - 1800
    del latest[sensors[1].serial_number]  # a new sensor, not on the topic yet

    run, sink = runner(sensors, Model(1), Clock(NOW))
    run.catch_up(latest, START)

    per_sensor = Counter(r.serial_number for r in sink.readings)
    assert per_sensor == {behind: 3, sensors[1].serial_number: len(list(ticks(START, NOW, 600)))}


def test_stop_ends_the_catch_up(sensors: list[Sensor]):
    stop = threading.Event()
    stop.set()
    run, sink = runner(sensors, Model(1), Clock(NOW))
    assert run.catch_up({}, START, stop) == 0


def test_late_readings_arrive_out_of_order_and_none_are_lost(sensors: list[Sensor]):
    clock = Clock(NOW)
    run, sink = runner(sensors, Model(1, late_rate=0.3, late_max_minutes=30), clock)
    run.catch_up({}, NOW - 3600)
    history = len(sink.readings)

    run.run(Steps(clock, steps=20))

    live = sink.readings[history:]
    last = max(run.after.values())
    assert len(live) == len(sensors) * len(list(ticks(NOW, last, 600)))
    assert len({r.event_id for r in live}) == len(live)
    times = [r.recorded_at for r in live]
    assert times != sorted(times)
