from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.v1.dependencies import get_us_delay_service
from app.schemas.common import ErrorResponse, SuccessResponse
from app.services.us_delays import USDelayIntelligenceService

router = APIRouter(
    prefix="/us-delays",
    tags=["US Delay Intelligence"],
)


@router.get(
    "/metadata",
    response_model=SuccessResponse[dict[str, object]],
    summary="Get US delay dataset metadata",
    description=(
        "Returns metadata describing aggregate US carrier-airport-month delay "
        "records; these records are not individual-flight predictions."
    ),
    responses={
        503: {
            "model": ErrorResponse,
            "description": "Dataset metadata is unavailable or invalid.",
        },
    },
)
def read_us_delay_metadata(
    service: Annotated[
        USDelayIntelligenceService,
        Depends(get_us_delay_service),
    ],
) -> SuccessResponse[dict[str, object]]:
    return SuccessResponse(data=service.get_dataset_metadata())
