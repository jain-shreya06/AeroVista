from fastapi import FastAPI

from app.api.v1.router import router as v1_router
from app.api.v1.endpoints.health import router as health_router
from app.shared.exceptions import register_exception_handlers

app = FastAPI(
    title="AeroVista API",
    description="Aviation intelligence API for India fare and US airline delay insights.",
    version="1.0.0",
)

register_exception_handlers(app)
app.include_router(v1_router, prefix="/api/v1")
app.include_router(health_router)
