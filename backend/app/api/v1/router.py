from fastapi import APIRouter

from app.api.v1.endpoints.india_fares import router as india_fares_router
from app.api.v1.endpoints.us_delays import router as us_delays_router

router = APIRouter()

router.include_router(india_fares_router)
router.include_router(us_delays_router)


@router.get("/")
async def read_api_root() -> dict[str, object]:
    return {
        "success": True,
        "data": {
            "service": "AeroVista API",
            "version": "v1",
        },
        "meta": {},
    }