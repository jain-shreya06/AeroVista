from fastapi import APIRouter

from app.schemas.common import SuccessResponse

router = APIRouter()


@router.get(
    "/health",
    response_model=SuccessResponse[dict[str, str]],
    response_model_exclude_none=True,
    summary="Check API liveness",
    description=(
        "Confirms that the API process can respond. This liveness check does not "
        "verify dataset availability or business-service readiness."
    ),
    tags=["Operational"],
)
async def read_health() -> SuccessResponse[dict[str, str]]:
    return {
        "success": True,
        "data": {
            "status": "healthy",
        },
        "meta": {},
    }
