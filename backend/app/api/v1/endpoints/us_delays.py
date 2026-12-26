from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.v1.dependencies import get_us_delay_service
from app.schemas.common import SuccessResponse
from app.services.us_delays import USDelayIntelligenceService

router = APIRouter(
    prefix="/us-delays",
    tags=["US Delay Intelligence"],
)


@router.get("/metadata", response_model=SuccessResponse[dict[str, object]])
def read_us_delay_metadata(
    service: Annotated[
        USDelayIntelligenceService,
        Depends(get_us_delay_service),
    ],
) -> SuccessResponse[dict[str, object]]:
    return SuccessResponse(data=service.get_dataset_metadata())
