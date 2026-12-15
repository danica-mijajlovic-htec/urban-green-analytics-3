from pydantic import BaseModel, ConfigDict


class CityResponse(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "examples": [
                {"id": 1, "name": "Berlin", "region": "Berlin", "country": "Germany"}
            ]
        },
    )

    id: int
    name: str
    region: str
    country: str


class NamedItemResponse(BaseModel):
    """Infrastructure type, growing system type or crop category."""

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "examples": [
                {"id": 1, "name": "Vertical Farming", "description": "Stacked layers"}
            ]
        },
    )

    id: int
    name: str
    description: str


class SensorTypeResponse(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "examples": [
                {
                    "id": 1,
                    "name": "Temperature",
                    "description": "Ambient temperature",
                    "unit": "°C",
                    "normal_min": 18.0,
                    "normal_max": 25.0,
                }
            ]
        },
    )

    id: int
    name: str
    description: str
    unit: str
    normal_min: float
    normal_max: float
