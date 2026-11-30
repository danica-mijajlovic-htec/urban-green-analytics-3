# Data

Urban Green's existing data, exported from the systems the company used before this platform.
The company and its data are synthetic.

| File | Contents |
| --- | --- |
| `reference_values.csv` | The code values the business uses: quality grades, sensor types, facility types, crop categories and API roles |
| `farms_export.csv` | Farms, with their address, facility type, floor area and number of growing beds |
| `sensors_export.csv` | Sensors, with their serial number, farm and type |
| `crops_export.csv` | Crops and their category |
| `harvests_export.csv` | The harvest log: farm, crop, quality grade, weight, when the harvest happened and when it was logged |
| `users_export.csv` | API user accounts, with their role and the farms they're assigned to |
| `economics/` | Crop prices, grade price multipliers, and monthly energy, water and operating cost rates |

All files are UTF-8 CSV with a header row. Fields that contain commas are quoted, and
timestamps are ISO 8601 in UTC. In `users_export.csv`, `assigned_farms` separates farms with
`;`.

The files keep the shape the old systems stored them in, which isn't necessarily the shape
this platform should use. Don't edit them. Your code reads them as they are.
