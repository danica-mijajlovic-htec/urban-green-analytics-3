"""Entry point of the Urban Green API."""

from fastapi import FastAPI

from api.routers import health

app = FastAPI(title="Urban Green API")

app.include_router(health.router)
