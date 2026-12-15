from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class CityResponse(BaseModel):
    """City available as a farm location."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(
        description="Unique city identifier.",
        examples=[1],
    )

    name: str = Field(
        description="City name.",
        examples=["Berlin"],
    )

    region: str = Field(
        description="Region in which the city is located.",
        examples=["Berlin"],
    )

    country: str = Field(
        description="Country in which the city is located.",
        examples=["Germany"],
    )


class NamedReferenceResponse(BaseModel):
    """Reference value identified by its name."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="Unique reference identifier.")
    name: str = Field(description="Reference value name.")
    description: str = Field(description="Reference value description.")


class InfrastructureTypeResponse(NamedReferenceResponse):
    """Available farm infrastructure type."""


class GrowingSystemTypeResponse(NamedReferenceResponse):
    """Available growing system type."""


class CropCategoryResponse(NamedReferenceResponse):
    """Available crop category."""


class SensorTypeResponse(NamedReferenceResponse):
    """Sensor type with measurement unit and normal range."""

    unit: str = Field(description="Measurement unit.")
    normal_min: Decimal = Field(description="Lower normal range limit.")
    normal_max: Decimal = Field(description="Upper normal range limit.")
