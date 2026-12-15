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
