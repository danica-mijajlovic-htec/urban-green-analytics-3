"""Start the simulator: `python -m simulator`."""

import logging
import signal
import sys
import threading
from datetime import UTC, datetime, time

from simulator.kafka import KafkaSink, latest_readings, wait_for_topic
from simulator.readings import Model, check_types
from simulator.runner import Runner
from simulator.sensors import DataError, first_harvest_day, load_sensors
from simulator.settings import Settings

log = logging.getLogger("simulator")


def main() -> None:
    """Load the sensors, wait for Kafka, send what is missing, then run live until stopped."""
    settings = Settings()
    logging.basicConfig(
        level=settings.log_level, format="{asctime} {levelname} {name} {message}", style="{"
    )
    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())

    try:
        sensors = load_sensors(settings.data_dir)
        check_types(sensors)
        start_day = settings.history_start or first_harvest_day(settings.data_dir)
    except DataError as e:
        log.error(str(e))
        sys.exit(1)
    history_start = int(datetime.combine(start_day, time(), UTC).timestamp())
    farms = len({s.farm.name for s in sensors})
    log.info(
        f"simulating {len(sensors)} sensors on {farms} farms, history from {start_day}, "
        f"a reading every {settings.interval_minutes} minutes"
    )

    servers, topic = settings.kafka_bootstrap_servers, settings.kafka_topic
    if not wait_for_topic(servers, topic, stop):
        return
    latest = latest_readings(servers, topic, depth=3 * len(sensors) + 1000)
    if latest:
        log.info(f"resuming: {len(latest)} of {len(sensors)} sensors already have readings")
    else:
        log.info(f"topic {topic} is empty, sending the full history first")

    model = Model(
        settings.seed, settings.out_of_range_rate, settings.late_rate, settings.late_max_minutes
    )
    runner = Runner(sensors, model, KafkaSink(servers, topic), settings.interval_minutes)
    sent = runner.catch_up(latest, history_start, stop)
    log.info(f"caught up after {sent} readings, now live")
    runner.run(stop)
    log.info(f"stopped after sending {runner.sent} readings")


if __name__ == "__main__":
    main()
