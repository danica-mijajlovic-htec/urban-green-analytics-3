from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from api.data_access.pagination import fetch_page
from api.db import get_session
from api.models import (
    City,
    CropCategory,
    GrowingSystemType,
    InfrastructureType,
    SensorType,
)


class ReferenceRepository:
    def __init__(self, session: Session):
        self.session = session

    def list_cities(self, limit: int, offset: int):
        return fetch_page(self.session, City, limit, offset)

    def list_infrastructure_types(self, limit: int, offset: int):
        return fetch_page(self.session, InfrastructureType, limit, offset)

    def list_growing_system_types(self, limit: int, offset: int):
        return fetch_page(self.session, GrowingSystemType, limit, offset)

    def list_sensor_types(self, limit: int, offset: int):
        return fetch_page(self.session, SensorType, limit, offset)

    def list_crop_categories(self, limit: int, offset: int):
        return fetch_page(self.session, CropCategory, limit, offset)


def get_reference_repository(
    session: Annotated[Session, Depends(get_session)],
) -> ReferenceRepository:
    return ReferenceRepository(session)
