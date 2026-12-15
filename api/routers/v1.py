from fastapi import APIRouter

from api.routers import crops, farms, reference, sensors

router = APIRouter(prefix="/v1")

router.include_router(reference.router)
router.include_router(farms.router)
router.include_router(sensors.router)
router.include_router(crops.router)
