from fastapi import APIRouter

from api.routers import reference

router = APIRouter(prefix="/v1")

router.include_router(reference.router)
