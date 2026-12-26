from fastapi import APIRouter

from app.api.v1.endpoints.india_fares import router as india_fares_router
from app.api.v1.endpoints.us_delays import router as us_delays_router
from app.schemas.common import SuccessResponse

router = APIRouter()

router.include_router(india_fares_router)
router.include_router(us_delays_router)


@router.get(
    "/",
    response_model=SuccessResponse[dict[str, str]],
    response_model_exclude_none=True,
    summary="Get API information",
    description="Returns the service name and current API namespace version.",
    tags=["API Information"],
)
async def read_api_root() -> SuccessResponse[dict[str, str]]:
    return {
        "success": True,
        "data": {
            "service": "AeroVista API",
            "version": "v1",
        },
        "meta": {},
    }