from api.schemas.common import Number, ResponseSchema


class IdName(ResponseSchema):
    id: int
    name: str


class NamedReference(ResponseSchema):
    id: int
    name: str
    description: str


class SensorTypeRead(NamedReference):
    unit: str
    normal_min: Number
    normal_max: Number


class CityRead(ResponseSchema):
    id: int
    name: str
    region: str
    country: str
