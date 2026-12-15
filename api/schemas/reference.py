from pydantic import BaseModel, ConfigDict, Field


class ReferenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(examples=[2])
    name: str = Field(examples=["Rooftop greenhouse"])


class CityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(examples=[4])
    name: str = Field(examples=["Berlin"])
    region: str = Field(examples=["Berlin"])
    country: str = Field(examples=["Germany"])


class ReferenceDetailOut(ReferenceOut):
    description: str = Field(examples=["Greenhouse on a building roof."])


class SensorTypeOut(ReferenceDetailOut):
    unit: str = Field(examples=["°C"])
    normal_min: float = Field(examples=[15.0])
    normal_max: float = Field(examples=[30.0])
