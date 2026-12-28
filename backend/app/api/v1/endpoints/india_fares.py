from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.v1.dependencies import get_india_fare_service
from app.schemas.common import (
    ErrorResponse,
    PageNumber,
    PageSize,
    ResponseMeta,
    SuccessResponse,
)
from app.schemas.india_fares import IndiaFareObservation
from app.services.india_fares import IndiaFareIntelligenceService

router = APIRouter(
    prefix="/india-fares",
    tags=["India Fare Intelligence"],
)


@router.get(
    "/metadata",
    response_model=SuccessResponse[dict[str, object]],
    summary="Get India fare dataset metadata",
    description=(
        "Returns metadata describing the India fare dataset. It does not represent "
        "live fare availability."
    ),
    responses={
        503: {
            "model": ErrorResponse,
            "description": "Dataset metadata is unavailable or invalid.",
        },
    },
)
def read_india_fare_metadata(
    service: Annotated[
        IndiaFareIntelligenceService,
        Depends(get_india_fare_service),
    ],
) -> SuccessResponse[dict[str, object]]:
    return SuccessResponse(data=service.get_dataset_metadata())


@router.get(
    "/flights",
    response_model=SuccessResponse[list[IndiaFareObservation]],
    summary="Discover historical India fare observations",
    description=(
        "Returns a page of observations from the historical India fare dataset in "
        "its processed source order. These records are not live flight availability "
        "or current prices."
    ),
    responses={
        503: {
            "model": ErrorResponse,
            "description": "The processed flight discovery dataset is unavailable.",
        },
    },
)
def read_india_fare_flights(
    service: Annotated[
        IndiaFareIntelligenceService,
        Depends(get_india_fare_service),
    ],
    page: PageNumber = Query(default=1, ge=1, description="One-based result page."),
    page_size: PageSize = Query(
        default=50,
        ge=1,
        le=200,
        description="Number of observations per page (maximum 200).",
    ),
) -> SuccessResponse[list[IndiaFareObservation]]:
    result = service.discover_flights(page=page, page_size=page_size)
    return SuccessResponse(
        data=list(result.observations),
        meta=ResponseMeta(pagination=result.pagination),
    )
