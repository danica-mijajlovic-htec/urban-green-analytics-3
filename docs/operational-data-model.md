# Operational Data Model

## 1. Overview

The operational data model defines the PostgreSQL schema for the Urban Green Analytics Platform. Its purpose is to organize the legacy CSV exports into a consistent relational structure that supports operational API access and subsequent analytical processing.

The design focuses on data integrity, normalization, maintainability, and reliable synchronization with downstream systems.

![Operational Data Model](operational-data-model.png)

The editable diagram source is available in [operational-data-model.dbml](operational-data-model.dbml).

## 2. Source Data

The operational model is based on six CSV files provided in the `data/` directory.

| Source file | Records | Content |
|---|---:|---|
| `farms_export.csv` | 75 | Farm locations and physical characteristics |
| `sensors_export.csv` | 525 | Registered sensors |
| `crops_export.csv` | 19 | Crop definitions |
| `harvests_export.csv` | 50,381 | Historical harvest records |
| `users_export.csv` | 84 | API users, roles and farm assignments |
| `reference_values.csv` | 24 | Business reference values |
| **Total** | **51,108** | |

The exports were analyzed to identify repeated values, relationships, missing attributes, duplicate identifiers, and numerical precision requirements.

Economic data from `data/economics/` is excluded from the operational schema because it belongs to a later module.

## 3. Entity Overview

The model consists of 13 tables connected through 12 foreign key relationships.

| Table | Purpose |
|---|---|
| `farms` | Stores farm identity, physical characteristics and infrastructure information. |
| `locations` | Stores distinct combinations of city, region and country. |
| `infrastructure_types` | Defines supported farm infrastructure types. |
| `growing_system_types` | Defines supported growing systems. |
| `sensors` | Stores individual sensor devices and their farm assignments. |
| `sensor_types` | Defines sensor types, measurement units and normal operating ranges. |
| `crops` | Stores supported crop varieties. |
| `crop_categories` | Defines business categories of crops. |
| `harvests` | Records individual harvest events, including quantity, quality and time. |
| `quality_grades` | Defines produce quality classifications. |
| `users` | Stores API user accounts and authentication-related information. |
| `roles` | Defines API user roles. |
| `user_farms` | Represents farm assignments for individual users. |

## 4. Design Decisions

### 4.1. Normalization and Reference Data

The original exports contain repeated business values and use names to represent relationships between entities.

The proposed model replaces these textual references with foreign keys and separates independently meaningful business entities into dedicated tables.

The reference export contains six distinct categories:

| Reference type | Number of values |
|---|---:|
| Sensor type | 7 |
| Quality grade | 5 |
| Crop category | 4 |
| Growing system type | 3 |
| API role | 3 |
| Infrastructure type | 2 |

Each category is represented by a separate lookup table.

A single generic reference table was considered but rejected because different reference categories have different attributes and validation requirements. In particular, measurement units and normal ranges apply only to sensor types.

Separate lookup tables provide clearer semantics, prevent references to incompatible categories, and avoid storing attributes that are not applicable to most reference values.

Descriptions are mandatory for reference values because they define the meaning of the corresponding business categories. Crop descriptions remain optional.

### 4.2. Geographic Location Modeling

The farm export contains 75 farms distributed across seven cities, six regions and one country.

Geographic information is stored in a dedicated `locations` table containing `city`, `region` and `country`. Each farm references a location, while its street address and coordinates remain part of the farm entity.

The combination of city, region and country is unique. Individual geographic names are not required to be globally unique.

Two alternatives were considered:

- Storing all geographic attributes directly in the `farms` table.
- Creating separate tables for countries, regions and cities.

The first approach introduces repeated geographic information across farms. The second provides stronger normalization of the geographic hierarchy but introduces additional relationships and maintenance requirements.

The selected approach balances consistency and simplicity. It supports geographical filtering and aggregation without requiring independent management of countries, regions and cities, which is not part of the current business requirements.

Limited redundancy within the location catalog is accepted as a deliberate trade-off.

### 4.3. User Roles and Farm Assignments

Each API user has exactly one role, represented by a foreign key to the `roles` table.

A separate user-role assignment table was considered but rejected because the requirements do not define users with multiple simultaneous API roles.

Farm access is represented through the `user_farms` junction table, which establishes a many-to-many relationship between users and farms.

The source data contains:

| Role | Users | Assigned farms per user |
|---|---:|---|
| Admin | 2 | 0 |
| Manager | 7 | 7–16 |
| Operator | 75 | 1 |

Administrators have global access and do not require explicit farm assignments. Managers are associated with the farms they oversee, while operators are associated with exactly one farm.

The number of assignments observed for managers in the export is not treated as a fixed business limit.

Storing a farm identifier directly in the `users` table was rejected because it would not support managers assigned to multiple farms. Storing a list of farm identifiers in a single column was also rejected because it would complicate querying and referential integrity.

The composite primary key `(user_id, farm_id)` prevents duplicate assignments. A previously deleted assignment is reactivated rather than inserted as a new row.

Role-specific assignment rules must be enforced transactionally during implementation, since ordinary foreign keys and row-level check constraints cannot enforce assignment counts across multiple tables.

Dashboard users are outside the scope of this operational access model because they use a separate access system.

### 4.4. Primary and Foreign Keys

Integer surrogate primary keys are used for independently identifiable entities.

Natural identifiers, such as farm names, crop names, email addresses and sensor serial numbers, are retained as unique business attributes rather than primary keys.

This separates database identity from business values and allows attributes to change without modifying foreign key references.

The `user_farms` table is an exception because a user-farm pair provides a meaningful composite identifier. An additional surrogate key would not be necessary under the selected assignment reactivation policy.

Foreign keys ensure that relationships reference existing records. Mandatory relationships are defined as `NOT NULL`.

## 5. Data Types and Constraints

Data types were selected using both the observed source values and the expected future requirements.

| Data type | Usage |
|---|---|
| `integer` | Primary keys, foreign keys and growing bed counts |
| `bigint` | Unix epoch timestamps |
| `text` | Names, descriptions, addresses, serial numbers and password hashes |
| `varchar(254)` | Email addresses |
| `numeric(8,6)` | Latitude |
| `numeric(9,6)` | Longitude |
| `numeric(10,2)` | Farm floor area |
| `numeric(12,2)` | Harvest weight |
| `numeric` | Sensor measurement boundaries |
| `boolean` | Soft deletion flag |

Integer identifiers provide sufficient capacity for the expected operational data volume.

Exact numeric types are used for weights and farm areas to avoid floating-point approximation in calculations. Coordinates preserve the six decimal places present in the exports.

Sensor boundaries use an unrestricted numeric type to support both integer and fractional measurement limits.

The model includes check constraints that ensure:

- Latitude is between -90 and 90 degrees.
- Longitude is between -180 and 180 degrees.
- Farm floor area is positive.
- Growing bed counts are non-negative.
- Harvest weight is positive.
- Sensor minimum values do not exceed maximum values.
- Harvest timestamps do not occur after their creation timestamps.
- Update timestamps do not precede creation timestamps.

Text attributes use `text` unless a meaningful length restriction exists. Email addresses have a length limit of 254 characters, with additional format and byte-length validation required during implementation.

Plain-text passwords are never stored. The `password_hash` column stores securely hashed credentials.

## 6. Timestamp Convention

All timestamps are stored as `bigint` values representing seconds since the Unix epoch in UTC.

This follows the project-wide convention and ensures consistent timestamp representation across PostgreSQL and downstream analytical systems.

Every table includes:

- `created_at`: the original creation time of the record.
- `updated_at`: the time of its most recent modification.
- `is_deleted`: whether the record has been logically deleted.

For harvest records, the original `logged_at` value is mapped to `created_at`, while `harvested_at` remains a separate attribute.

This preserves the distinction between the actual harvest event and the time it was recorded.

During initial import, `updated_at` can be initialized from `created_at` when no modification history is available, provided that the initial synchronization includes all imported records.

The creation timestamp remains unchanged during subsequent updates.

## 7. Soft Delete and Uniqueness

Records are logically deleted by setting `is_deleted` to `true` instead of physically removing them.

Every modification, including logical deletion and reactivation, must update `updated_at`.

This allows downstream pipelines to detect deleted records and maintain a consistent representation of operational data.

### Uniqueness strategy

Global uniqueness is retained for farm names, email addresses, crop names, sensor serial numbers and lookup values.

A farm name is treated as a persistent business identifier. A logically deleted farm therefore continues to reserve its name. If the same farm resumes operations, its existing record can be reactivated.

A partial unique index restricted to active farms was considered. Although it would permit name reuse, it was rejected in favor of preserving a consistent farm identity across historical records.

The same principle applies to stable reference values, geographical locations and user-farm assignments.

This policy assumes that business identifiers should not be reassigned to different entities after deletion.

### Referential integrity

Foreign keys use `ON DELETE RESTRICT` to prevent accidental physical deletion of referenced records.

However, this does not enforce soft deletion rules because logical deletion is an update operation.

During implementation, the application must prevent physical deletion and enforce consistent handling of related active records.

Historical harvest records should remain available when a farm is deactivated. Active sensor and user assignments must be handled consistently, ensuring that role-specific assignment requirements are not violated.

Lookup values and locations should not be deactivated while they are required by active entities.

These operations should be performed transactionally.

## 8. Indexing Strategy

Primary key and unique constraints automatically provide indexes for their corresponding columns.

Additional indexes are limited to expected operational and synchronization access patterns.

| Table | Index | Purpose |
|---|---|---|
| `sensors` | `farm_id` | Retrieve sensors belonging to a farm. |
| `harvests` | `(farm_id, harvested_at)` | Retrieve harvest records for a farm within a time range. |
| `harvests` | `updated_at` | Support incremental synchronization of harvest records. |

The composite primary key of `user_farms` supports efficient retrieval of farm assignments by user identifier.

Additional indexes on individual foreign keys and small lookup tables are deferred until actual query patterns justify them.

An index on `updated_at` supports incremental extraction but does not guarantee synchronization correctness by itself. The downstream synchronization strategy must account for records that share the same second-level timestamp.

## 9. Conclusion

The proposed model organizes the legacy exports into a relational schema that preserves all relevant business information while reducing unnecessary duplication.

It supports role-based farm access, consistent reference data, historical harvest records, soft deletion and incremental analytical synchronization.

The design prioritizes explicit relationships, data integrity and maintainability while avoiding unnecessary complexity beyond the current project requirements.

Database creation, migrations, application-level validation and synchronization implementation are deferred to subsequent tickets.