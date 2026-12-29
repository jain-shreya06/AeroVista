from datetime import date
from typing import Annotated, get_args

from fastapi import APIRouter, Depends, Query
from fastapi.exceptions import RequestValidationError

from app.api.v1.dependencies import get_india_fare_service
from app.schemas.common import (
    ErrorResponse,
    PageNumber,
    PageSize,
    SuccessResponse,
)
from app.schemas.india_fares import (
    IndiaFareComparisonResponse,
    IndiaFareDiscoveryMeta,
    IndiaFareDiscoveryResponse,
    IndiaFareSortField,
    IndiaFareSortOrder,
)
from app.services.india_fares import (
    IndiaFareComparisonValidationError,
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
    "/compare",
    response_model=IndiaFareComparisonResponse,
    summary="Compare historical India fare observations",
    description=(
        "Groups recorded historical fare observations by exact airline label for "
        "the requested source, destination, parsed journey date, and stop count. "
        "The dataset does not identify a fare currency. Results are not live fare "
        "availability, equivalent ticket offers, or airline recommendations."
    ),
    responses={
        503: {
            "model": ErrorResponse,
            "description": "The processed flight comparison dataset is unavailable.",
        },
    },
)
def compare_india_fares(
    service: Annotated[
        IndiaFareIntelligenceService,
        Depends(get_india_fare_service),
    ],
    source: str = Query(..., min_length=1, description="Exact source city label."),
    destination: str = Query(
        ...,
        min_length=1,
        description="Exact destination city label.",
    ),
    journey_date: date = Query(
        ...,
        description="Journey date in ISO format (YYYY-MM-DD).",
    ),
    total_stops: int = Query(
        ...,
        ge=0,
        le=4,
        description="Exact number of stops, from 0 through 4.",
    ),
) -> IndiaFareComparisonResponse:
    try:
        result = service.compare_fares(
            source=source,
            destination=destination,
            journey_date=journey_date,
            total_stops=total_stops,
        )
    except IndiaFareComparisonValidationError as error:
        validation_errors = []
        for detail in error.validation_error.errors():
            location = detail.get("loc", ())
            if not location:
                location = ("query",)
            else:
                location = ("query", *location)
            validation_errors.append({**detail, "loc": location})
        raise RequestValidationError(validation_errors) from error
    return IndiaFareComparisonResponse(data=result)


@router.get(
    "/flights",
    response_model=IndiaFareDiscoveryResponse,
    summary="Discover historical India fare observations",
    description=(
        "Returns a page of historical India fare observations with descriptive "
        "statistics for all matching records. Results retain processed source "
        "order when sort_by is omitted; explicit sorting is stable and supports "
        "price, journey_date_parsed, duration_minutes, "
        "departure_minutes_after_midnight, total_stops, airline, source, and "
        "destination. These records are not live flight availability or current "
        "prices."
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
    sort_by: str | None = Query(
        default=None,
        description=(
            "Sort field: price, journey_date_parsed, duration_minutes, "
            "departure_minutes_after_midnight, total_stops, airline, source, "
            "or destination. Defaults to ascending when sort_order is omitted."
        ),
        json_schema_extra={"enum": list(get_args(IndiaFareSortField))},
    ),
    sort_order: str | None = Query(
        default=None,
        description="Sort direction: asc or desc; requires sort_by.",
        json_schema_extra={"enum": list(get_args(IndiaFareSortOrder))},
    ),
) -> IndiaFareDiscoveryResponse:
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
            sort_by=sort_by,
            sort_order=sort_order,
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
    return IndiaFareDiscoveryResponse(
        data=list(result.observations),
        meta=IndiaFareDiscoveryMeta(
            pagination=result.pagination,
            summary=result.summary,
        ),
    )
