# Sensor simulator

Urban Green's farms don't exist, so neither do their sensors. This service stands in for
them. It publishes a reading from every sensor in `data/sensors_export.csv` to Kafka, first
the history back to the start of the harvest log, then a new reading from every sensor every
10 minutes for as long as it runs.

You don't need to change it. It's here so the rest of the platform has telemetry to work
with, and it's built the way the other services should be: one folder, its own README, every
setting from the environment, and tests.

## Running it

The simulator needs a running Kafka with the topic already created. Creating the topic is
your job, since its partitions and retention are design decisions. Until the topic exists
the simulator waits and says what it's waiting for in its log.

Once Kafka is in `docker-compose.yaml`, add this service next to it:

```yaml
  simulator:
    build: services/simulator
    env_file: .env
    volumes:
      - ./data:/data:ro
    depends_on:
      kafka:
        condition: service_healthy
    restart: unless-stopped
```

It assumes your Kafka service is called `kafka` and has a healthcheck. Adjust the names to
match yours.

## What it sends

Every message is one reading, as JSON, keyed by the sensor's serial number so that one
sensor's readings stay in order on one partition:

```json
{"event_id": "0b8e…", "serial_number": "UG-001-1-4E80F1", "recorded_at": 1719835200, "value": 22.41}
```

- `recorded_at` is when the reading was taken, in epoch seconds (UTC). Kafka's own message
  timestamp is when it was sent, which isn't the same thing.
- `event_id` is the same every time a given sensor's reading for a given time is produced.
  Use it to recognise a reading you have already seen.
- A reading carries no farm, unit or sensor type. Like a real device, it only knows its serial
  number. Everything else comes from the operational data.

### Values

Each reading covers the time since that sensor's previous reading:

- Temperature, humidity, light, pH and CO2 report the average over that time.
- Energy (kWh) and water (litres) report what was used in that time, not a running meter
  total. Adding up a sensor's readings over a month gives that month's use.

Grow lights are on from 05:00 to 21:00 UTC, and most readings follow them. Energy and water
use scale with the farm's floor area and type, and both rise in summer.

### History, then live

On its first start, with the topic empty, the simulator sends one reading per sensor per day
from the start of the harvest log until yesterday. That's about 1.3 million messages and
takes a minute or two. From yesterday onwards it uses the full interval, and then it keeps
sending live readings on the interval.

When it restarts, it reads the end of the topic to find each sensor's newest reading and
carries on from there. A restart doesn't leave gaps and doesn't send anything twice. If the
topic is emptied or recreated, the next start sends the history again. Stopping it with
`docker compose stop` sends any late readings it's still holding back first. Killing it loses
them, the way a real device loses its buffer when the power goes.

The topic's retention decides how long all of this stays in Kafka. Kafka's default removes
messages a week after they were sent, history included.

### Not every reading is clean

Like real sensors, these ones misbehave now and then:

- A small share of readings are out of range: values a sensor of that type can't produce, or
  a meter that reported nothing. The normal range for each type is in
  `data/reference_values.csv`.
- A share of live readings arrive late, up to two hours after `recorded_at`, behind newer
  readings from the same sensor.

Both rates are settings, so you can turn them up while testing or off entirely.

## Settings

Every setting is optional. Set them in `.env`.

| Variable | Default | What it does |
| --- | --- | --- |
| `SIMULATOR_KAFKA_BOOTSTRAP_SERVERS` | `kafka:9092` | Kafka brokers to connect to |
| `SIMULATOR_KAFKA_TOPIC` | `sensor-readings` | Topic to publish to |
| `SIMULATOR_INTERVAL_MINUTES` | `10` | Minutes between live readings, 1 to 1440 |
| `SIMULATOR_HISTORY_START` | the first harvest's date | First day of the history, as `YYYY-MM-DD` |
| `SIMULATOR_DATA_DIR` | `/data` | Where the seed export is mounted |
| `SIMULATOR_SEED` | `20200101` | Changes every value, but not which readings exist |
| `SIMULATOR_OUT_OF_RANGE_RATE` | `0.002` | Share of readings that are out of range |
| `SIMULATOR_LATE_RATE` | `0.01` | Share of live readings that arrive late |
| `SIMULATOR_LATE_MAX_MINUTES` | `120` | The most a late reading is delayed |
| `SIMULATOR_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING` or `ERROR` |

Every variable starts with `SIMULATOR_`, including the Kafka address that other services will
also need. Each service reads its own variables, so moving one service to a different broker
never moves another by accident.

An interval of a few minutes or less makes the smallest farms' water readings drop below the
type's minimum of 1 litre, so they'd look like faults.

## Development

The simulator is a separate uv project with its own lockfile, so changes to the platform's
dependencies can't break its image. Run its tests from the repository root:

```
uv run --project services/simulator pytest
```

| File | What's in it |
| --- | --- |
| `src/simulator/settings.py` | The settings above |
| `src/simulator/sensors.py` | Reads farms and sensors from `data/` |
| `src/simulator/readings.py` | What each sensor reports, and the faults |
| `src/simulator/timeline.py` | When readings happen: daily history, then the interval |
| `src/simulator/runner.py` | Sends what each sensor is missing, then runs live |
| `src/simulator/kafka.py` | Waiting for the topic, resuming, and sending |
