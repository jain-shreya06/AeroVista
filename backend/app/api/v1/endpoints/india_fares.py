from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.exceptions import RequestValidationError

from app.api.v1.dependencies import get_india_fare_service
from app.schemas.common import (
    ErrorResponse,
    PageNumber,
    PageSize,
    ResponseMeta,
    SuccessResponse,
)
from app.schemas.india_fares import IndiaFareObservation
from app.services.india_fares import (
    IndiaFareFilterValidationError,
    IndiaFareIntelligenceService,
)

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
    airline: str | None = Query(default=None, description="Exact airline label."),
    source: str | None = Query(default=None, description="Exact source label."),
    destination: str | None = Query(
        default=None,
        description="Exact destination label.",
    ),
    total_stops: int | None = Query(
        default=None,
        ge=0,
        description="Exact number of stops.",
    ),
    journey_date_from: date | None = Query(
        default=None,
        description="Inclusive lower bound for the parsed journey date.",
    ),
    journey_date_to: date | None = Query(
        default=None,
        description="Inclusive upper bound for the parsed journey date.",
    ),
    price_min: int | None = Query(
        default=None,
        ge=0,
        description="Inclusive lower bound for the integer fare value.",
    ),
    price_max: int | None = Query(
        default=None,
        ge=0,
        description="Inclusive upper bound for the integer fare value.",
    ),
    duration_min: int | None = Query(
        default=None,
        ge=0,
        description="Inclusive lower bound for parsed duration in minutes.",
    ),
    duration_max: int | None = Query(
        default=None,
        ge=0,
        description="Inclusive upper bound for parsed duration in minutes.",
    ),
) -> SuccessResponse[list[IndiaFareObservation]]:
    try:
        result = service.discover_flights(
            page=page,
            page_size=page_size,
            airline=airline,
            source=source,
            destination=destination,
            total_stops=total_stops,
            journey_date_from=journey_date_from,
            journey_date_to=journey_date_to,
            price_min=price_min,
            price_max=price_max,
            duration_min=duration_min,
            duration_max=duration_max,
        )
    except IndiaFareFilterValidationError as error:
        validation_errors = []
        for detail in error.validation_error.errors():
            location = detail.get("loc", ())
            if not location:
                location = ("query", "journey_date_from", "journey_date_to")
            else:
                location = ("query", *location)
            validation_errors.append({**detail, "loc": location})
        raise RequestValidationError(validation_errors) from error
    return SuccessResponse(
        data=list(result.observations),
        meta=ResponseMeta(pagination=result.pagination),
    )
