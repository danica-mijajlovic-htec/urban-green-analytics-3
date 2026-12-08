## Seed data

On the first start, after the schema scripts, the scripts `15` to `20` load the
export files in [`data/`](../../data) into the schema. Nothing is done by hand,
and no generated copy of the data is committed: the scripts read the files directly.

`data/` is mounted read-only into the container as `/data`.

What is loaded:

| Source file | Tables |
|---|---|
| `reference_values.csv` | `roles`, `quality_grades`, `sensor_types`, `infrastructure_types`, `growing_system_types`, `crop_categories` |
| `farms_export.csv` | `cities` (one row per distinct city, region and country), `farms` |
| `crops_export.csv` | `crops` |
| `sensors_export.csv` | `sensors` |
| `harvests_export.csv` | `harvests` |

Not loaded:

- `users_export.csv`: passwords have to be hashed with the API's own code, so
  the API loads users in a later ticket.
- `economics/`: prices and tariffs don't belong in the operational database.

### How

The load runs in two stages, the standard way to move a flat export into a
normalized schema:

| Script | What it does |
|---|---|
| `15_staging_create_and_copy.sql` | Creates the `staging` schema with one table per file, every column `text`, and loads each file with `COPY … (FORMAT csv, HEADER MATCH)`. `HEADER MATCH` fails if a file's columns don't match its staging table. |
| `16_load_lookups_and_cities.sql` | Fills the lookup tables from `reference_values` and `cities` from the distinct farm locations. |
| `17_load_farms_and_crops.sql` | Fills `farms` and `crops`, resolving names to keys with joins. |
| `18_load_sensors_and_harvests.sql` | Fills `sensors` and `harvests`, converting the harvest timestamps. |
| `19_checks.sql` | Compares every loaded table with its source and fails the start if a count differs. |
| `20_staging_drop.sql` | Drops the `staging` schema. |

Every table is filled by one set-based `INSERT … SELECT`. The scripts follow
the foreign keys: lookups and cities first, then farms and crops, then sensors
and harvests.

Lookup tables come from `reference_values.csv`, not from `SELECT DISTINCT`
over the data, because only that file has the descriptions, units and normal
ranges. A distinct value in the data that is missing from the reference list
makes its join fail, and `19_checks.sql` catches it.

### Timestamps

The schema stores timestamps as `bigint` seconds since the Unix epoch, in UTC.

| Column | Value |
|---|---|
| `harvests.harvested_at` | `harvested_at` from the export, converted to epoch seconds |
| `harvests.created_at` | `logged_at` from the export, converted to epoch seconds |
| every other `created_at`, and every `updated_at` | `1788998400`, i.e. `2026-09-10T00:00:00Z` |

The export files other than the harvest log have no timestamps of their own,
so every row from the old systems gets the same fixed migration time: the
first midnight after the last logged harvest (`2026-09-09T23:30:00Z`). A fixed
value gives every fresh clone the same data, and it is later than every
`logged_at`, so `updated_at` is never before `created_at`. Every loaded row has
`is_deleted = false`.

### Checks

A row that silently fails to join is the most common bug in this kind of load,
and an inner join drops it without an error. `19_checks.sql` therefore:

- compares the row count of every loaded table with its source in `staging`,
- checks that the time between `harvested_at` and `created_at` adds up to the
  same total as in the export.

Any mismatch raises an error and stops the start. The logs show the result:

```
docker compose logs postgres | grep 'seed load'
```

## Health check

The health check passes only when the server accepts TCP connections **and**
the `staging` schema is gone. During the first start the server only listens on
a local socket, so it doesn't report healthy halfway through the scripts. If
the seed load fails, `staging` is left behind and the container stays
`unhealthy`.

## Troubleshooting

If a script fails, the first start stops, and `restart: unless-stopped` starts
the container again. The scripts don't run a second time, so the database comes
up with whatever was loaded before the error, and the container is reported
`unhealthy`. Read the error, then start from scratch:

```
docker compose logs postgres | grep -E 'ERROR|seed load'
docker compose down -v
docker compose up -d postgres
```

Never edit the export files to make the load pass. If the data looks wrong, ask.