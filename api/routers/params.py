from typing import Annotated

from fastapi import Path

from api.schemas.common import BIGINT_MAX

ResourceId = Annotated[
    int, Path(ge=1, le=BIGINT_MAX, description="Id of the resource.")
]
