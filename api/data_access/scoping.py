"""Turn an Access into SQL, so scoping happens inside the query."""

from typing import Any

from sqlalchemy import true

from api.authorization import Access


def in_scope(farm_column: Any, access: Access) -> Any:
    """A WHERE condition that keeps only rows of the allowed farms.

    Pass the column that holds the farm: Farm.id for farms,
    Sensor.farm_id for sensors, Harvest.farm_id for harvests.
    """
    if access.farm_ids is None:
        return true()
    return farm_column.in_(sorted(access.farm_ids))
