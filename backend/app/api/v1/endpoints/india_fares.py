from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.v1.dependencies import get_india_fare_service
from app.schemas.common import SuccessResponse
from app.services.india_fares import IndiaFareIntelligenceService

router = APIRouter(
    prefix="/india-fares",
    tags=["India Fare Intelligence"],
)


@router.get("/metadata", response_model=SuccessResponse[dict[str, object]])
def read_india_fare_metadata(
    service: Annotated[
        IndiaFareIntelligenceService,
        Depends(get_india_fare_service),
    ],
) -> SuccessResponse[dict[str, object]]:
    return SuccessResponse(data=service.get_dataset_metadata())
