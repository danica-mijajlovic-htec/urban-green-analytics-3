# Data model


## City:
A city is a real thing in the business: it has its own attributes (name, region, country) that describe the city, not the farm. Those facts depend on the city, so they should be stored once, in one place. In the export they are repeated on every farm row, and if one of them ever changed or had a typo, you would have to update dozens of rows and could easily miss one.

## Farm:
A farm is a real physical site and the central entity of the platform: sensors, harvest logs and user access all belong to a farm. Its own facts (name, address, coordinates, floor area, number of growing beds) describe this one site, so they live on the farm. City, region and country do not: they describe the city, so the farm keeps only a `city_id`. The two types (infrastructure and growing system) come from small fixed lists, so the farm points to those lists instead of repeating text on every row. Every relationship goes through the surrogate id, because a farm name can be reused after a farm is deleted. The name is therefore unique only among live rows.

## quality_grade, sensor_type, infrastructure_type, growing_system_type, crop_category, role:
A lookup table is a small fixed list that many other records point to. The export keeps six kinds of these values in one file, and we give each kind its own table, so a foreign key can only point to the right kind of value. A farm cannot reference a quality grade as its infrastructure type, and the database refuses it. Each table holds the value's name and description, and sensor_type also holds the unit and normal range, which only make sense for sensors. Values are stored once and referenced by id, which prevents typos and lets a value be renamed in one place. The name is unique only among live rows, so a deleted value does not block its name forever. The trade-off is six small tables and a few more joins. The rejected alternative is a single table like the export, which needs fewer tables but cannot protect the foreign keys and leaves the sensor columns empty for the other kinds.

## Sensor:
A sensor is a physical device installed on one farm, so it belongs to exactly one farm and points to it with a `farm_id`. Its own facts are the `serial_number`, which identifies the device, and its type, which comes from `sensor_type`, so the unit and normal range are stored once per type and not repeated on every sensor. The table holds the devices only, not their readings, because the export contains none. The serial number is unique only among live rows, so a deleted sensor does not block its number forever, and every relationship goes through the surrogate id. Deleting a farm does not delete its sensors automatically, because we never run a real DELETE; when a farm is marked deleted, its sensors are marked deleted too in the same transaction, with a new updated_at.

## Crop:
A crop is a kind of produce that Urban Green grows, such as parsley, spinach or pea shoots, and it is global: it does not belong to any farm, because every farm can harvest it and every role can read it. Its own facts are the name and a description, while its category (leafy greens, herbs, microgreens or specialty crops) comes from `crop_category`, so the category is stored once and not repeated on every crop. A crop is linked to farms only through harvests, which is where the one-to-many relationship to harvest lives. The name is unique only among live rows, so a deleted crop does not block its name forever, and every relationship goes through the surrogate id, because the export links harvests to crops by name.

## Harvest:
A harvest is one logged event where a certain weight of one crop, at one quality grade, was harvested on one farm, so it points to its farm, its crop and its grade with foreign keys, and it is the place where farms and crops meet. Its own facts are the weight and two moments in time: `harvested_at`, when the crop was actually picked, and `created_at`, when someone entered it, which can be hours or days later, so both are kept. The quality grade comes from `quality_grade`, which lets us measure the share of rejected produce (Grade E) over total weight. Unlike sensors, harvests are the history of what a farm produced, so deleting a crop or a farm does not silently remove them, and any cascade is a business decision recorded in the document. The table has no natural unique key, because the export has no harvest ID, and every relationship goes through the surrogate id.

## Account:
A user is a person who signs in to the platform through the API, and one table covers everyone: admins, managers and operators are not separate tables, they differ only by their role, which comes from the role table. The table is called account because user is a reserved word in Postgres. Its own facts are the email, the full name and a password hash, never the password itself. Which farms a user may see is not stored here, because one user can have several farms and one farm several users, so that link lives in `user_farm`. The email is unique only among live rows, so a deleted account does not block its address forever, and every relationship goes through the surrogate id.

## User farm:
A user farm is one assignment of a user to a farm. It exists because the relationship is many-to-many: a manager oversees several farms and a farm can have several users, so each pair gets its own row. The export stores this as a semicolon-separated list in one cell, so on import each name becomes one row. Admins have no rows because they see everything, and an operator has exactly one, a rule enforced by the API and not by the table. The rejected alternative is a `farm_id` column on account, which would treat operators differently and could not hold a manager's several farms. Removing an assignment only marks the row as deleted, so the pair is unique only among live rows.

## Unique constraints:
A plain unique constraint would also count deleted rows, so a deleted farm would block its name forever. DBML cannot express a partial index, so the model carries each rule as a note and the real indexes are listed here. They are created in the next ticket.

```sql
CREATE UNIQUE INDEX uq_city_name_region_country ON city (name, region, country) WHERE is_deleted = false;
CREATE UNIQUE INDEX uq_farm_name ON farm (name) WHERE is_deleted = false;
CREATE UNIQUE INDEX uq_sensor_serial_number ON sensor (serial_number) WHERE is_deleted = false;
CREATE UNIQUE INDEX uq_crop_name ON crop (name) WHERE is_deleted = false;
CREATE UNIQUE INDEX uq_account_email ON account (lower(email)) WHERE is_deleted = false;
CREATE UNIQUE INDEX uq_user_farm_user_id_farm_id ON user_farm (user_id, farm_id) WHERE is_deleted = false;
CREATE UNIQUE INDEX uq_quality_grade_name ON quality_grade (name) WHERE is_deleted = false;
CREATE UNIQUE INDEX uq_sensor_type_name ON sensor_type (name) WHERE is_deleted = false;
CREATE UNIQUE INDEX uq_infrastructure_type_name ON infrastructure_type (name) WHERE is_deleted = false;
CREATE UNIQUE INDEX uq_growing_system_type_name ON growing_system_type (name) WHERE is_deleted = false;
CREATE UNIQUE INDEX uq_crop_category_name ON crop_category (name) WHERE is_deleted = false;
CREATE UNIQUE INDEX uq_role_name ON role (name) WHERE is_deleted = false;
```



