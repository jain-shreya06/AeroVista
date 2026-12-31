from datetime import date
from typing import Annotated, Literal, get_args

from fastapi import APIRouter, Depends, Query, Request
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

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
    IndiaFareIntelligenceRequest,
    IndiaFareIntelligenceResponse,
    IndiaFareSortField,
    IndiaFareSortOrder,
)
from app.services.india_fares import (
    IndiaFareComparisonValidationError,
    IndiaFareFilterValidationError,
    IndiaFareIntelligenceValidationError,
    IndiaFareIntelligenceService,
)

router = APIRouter(
    prefix="/india-fares",
    tags=["India Fare Intelligence"],
)

_INDIA_FARE_INTELLIGENCE_QUERY_KEYS = frozenset(
    {
        "airline",
        "source",
        "destination",
        "total_stops",
        "journey_date_from",
        "journey_date_to",
        "price_min",
        "price_max",
        "duration_min",
        "duration_max",
        "inspect_scenario",
        "inspect_bin",
        "observation_limit",
    }
)


def _intelligence_validation_location(
    message: str,
    values: dict[str, object],
) -> tuple[str, ...]:
    if "journey_date_from" in message:
        return ("query", "journey_date_from")
    if "price_min" in message:
        return ("query", "price_min")
    if "duration_min" in message:
        return ("query", "duration_min")
    if "observation_limit" in message:
        return ("query", "observation_limit")
    if "inspect_scenario and inspect_bin" in message:
        field = (
            "inspect_scenario"
            if values.get("inspect_scenario") is None
            else "inspect_bin"
        )
        return ("query", field)
    return ("query",)


def _intelligence_validation_errors(
    error: ValidationError,
    values: dict[str, object],
) -> list[dict[str, object]]:
    validation_errors = []
    for detail in error.errors():
        location = detail.get("loc", ())
        if location:
            location = ("query", *location)
        else:
            location = _intelligence_validation_location(
                str(detail.get("msg", "")),
                values,
            )
        validation_errors.append({**detail, "loc": location})
    return validation_errors


def _reject_unknown_intelligence_query_keys(request: Request) -> None:
    unexpected_keys = (
        request.query_params.keys() - _INDIA_FARE_INTELLIGENCE_QUERY_KEYS
    )
    if unexpected_keys:
        raise RequestValidationError(
            [
                {
                    "loc": ("query", key),
                    "type": "extra_forbidden",
                    "msg": "Extra inputs are not permitted.",
                    "input": request.query_params.get(key),
                }
                for key in sorted(unexpected_keys)
            ]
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
    "/intelligence",
    response_model=IndiaFareIntelligenceResponse,
    summary="Analyze historical India fare observations",
    description=(
        "Returns fare intelligence for the historical observations matching the "
        "approved discovery filters. Optional histogram inspection is limited "
        "to a selected scenario and bin; results are not live fare availability. "
        "The historical dataset does not establish the currency of fare values, "
        "and no currency is assigned; do not infer INR or convert the values."
    ),
    responses={
        503: {
            "model": ErrorResponse,
            "description": "The processed flight intelligence dataset is unavailable.",
        },
    },
)
def read_india_fare_intelligence(
    _: Annotated[None, Depends(_reject_unknown_intelligence_query_keys)],
    service: Annotated[
        IndiaFareIntelligenceService,
        Depends(get_india_fare_service),
    ],
    airline: str | None = Query(default=None, description="Exact airline label."),
    source: str | None = Query(default=None, description="Exact source label."),
    destination: str | None = Query(
        default=None,
        description="Exact destination label.",
    ),
    total_stops: int | None = Query(default=None, ge=0),
    journey_date_from: date | None = Query(
        default=None,
        description=(
            "Inclusive lower bound on the parsed journey date, not an "
            "observation or collection timestamp."
        ),
    ),
    journey_date_to: date | None = Query(
        default=None,
        description=(
            "Inclusive upper bound on the parsed journey date, not an "
            "observation or collection timestamp."
        ),
    ),
    price_min: int | None = Query(
        default=None,
        ge=0,
        description=(
            "Minimum fare value; no currency is assigned, so do not infer "
            "INR or convert it."
        ),
    ),
    price_max: int | None = Query(
        default=None,
        ge=0,
        description=(
            "Maximum fare value; no currency is assigned, so do not infer "
            "INR or convert it."
        ),
    ),
    duration_min: int | None = Query(default=None, ge=0),
    duration_max: int | None = Query(default=None, ge=0),
    inspect_scenario: Literal["original", "outlier_excluded"] | None = Query(
        default=None,
    ),
    inspect_bin: int | None = Query(default=None, ge=0),
    observation_limit: int | None = Query(
        default=None,
        ge=1,
        le=100,
        description=(
            "When inspection is requested and this is omitted, the effective "
            "default is 25 observations."
        ),
    ),
) -> IndiaFareIntelligenceResponse:
    query_values = {
        "airline": airline,
        "source": source,
        "destination": destination,
        "total_stops": total_stops,
        "journey_date_from": journey_date_from,
        "journey_date_to": journey_date_to,
        "price_min": price_min,
        "price_max": price_max,
        "duration_min": duration_min,
        "duration_max": duration_max,
        "inspect_scenario": inspect_scenario,
        "inspect_bin": inspect_bin,
        "observation_limit": observation_limit,
    }
    query_values = {
        key: value for key, value in query_values.items() if value is not None
    }
    try:
        validated_query = IndiaFareIntelligenceRequest(**query_values)
    except ValidationError as error:
        raise RequestValidationError(
            _intelligence_validation_errors(error, query_values)
        ) from error

    service_arguments = validated_query.model_dump(exclude={"observation_limit"})
    if "observation_limit" in validated_query.model_fields_set:
        service_arguments["observation_limit"] = validated_query.observation_limit

    try:
        result = service.calculate_fare_intelligence(**service_arguments)
    except IndiaFareFilterValidationError as error:
        raise RequestValidationError(
            _intelligence_validation_errors(error.validation_error, query_values)
        ) from error
    except IndiaFareIntelligenceValidationError as error:
        raise RequestValidationError(
            [
                {
                    "loc": ("query", "inspect_bin"),
                    "type": "value_error",
                    "msg": str(error),
                    "input": error.value,
                }
            ]
        ) from error
    return IndiaFareIntelligenceResponse(data=result)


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
