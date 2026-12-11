from fastapi import FastAPI

from app.routers import health

app = FastAPI(title="Urban green API")

app.include_router(health.router)
