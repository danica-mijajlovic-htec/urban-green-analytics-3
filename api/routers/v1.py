from fastapi import APIRouter

from api.routers import farms, reference

router = APIRouter(prefix="/v1")

router.include_router(reference.router)
router.include_router(farms.router)
