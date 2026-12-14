from pydantic import BaseModel, ConfigDict


class LookupResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    description: str


class SensorTypeResponse(LookupResponse):
    unit: str
    normal_min: float
    normal_max: float


class CityResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    region: str
    country: str
