from __future__ import annotations

from datetime import date
from typing import Annotated

from pydantic import (
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StrictStr,
    model_validator,
)

from .common import PaginationRequest, SchemaModel

NonNegativeCount = Annotated[StrictInt, Field(ge=0)]


class IndiaFareObservation(SchemaModel):
    """A processed India fare observation with original and derived values.

    Original CSV headers are accepted as input aliases. Public serialization
    uses snake_case names; the technical source row number is not exposed.
    """

    model_config = ConfigDict(
        extra="forbid",
        populate_by_name=True,
        allow_inf_nan=False,
    )

    airline: StrictStr = Field(
        validation_alias="Airline",
        serialization_alias="airline",
        description="Original airline label, preserved as supplied.",
    )
    date_of_journey: StrictStr = Field(
        validation_alias="Date_of_Journey",
        serialization_alias="date_of_journey",
        description="Original journey-date string, preserved as supplied.",
    )
    source: StrictStr = Field(
        validation_alias="Source",
        serialization_alias="source",
        description="Original departure-city label.",
    )
    destination: StrictStr = Field(
        validation_alias="Destination",
        serialization_alias="destination",
        description="Original destination-city label.",
    )
    route: StrictStr | None = Field(
        validation_alias="Route",
        serialization_alias="route",
        description="Original route string; null when missing in the source.",
    )
    dep_time: StrictStr = Field(
        validation_alias="Dep_Time",
        serialization_alias="dep_time",
        description="Original departure-time string.",
    )
    arrival_time: StrictStr = Field(
        validation_alias="Arrival_Time",
        serialization_alias="arrival_time",
        description="Original arrival-time string; embedded dates are unchanged.",
    )
    duration: StrictStr = Field(
        validation_alias="Duration",
        serialization_alias="duration",
        description="Original duration string.",
    )
    total_stops: StrictStr | None = Field(
        validation_alias="Total_Stops",
        serialization_alias="total_stops",
        description="Original stop-count label; null when missing in the source.",
    )
    additional_info: StrictStr = Field(
        validation_alias="Additional_Info",
        serialization_alias="additional_info",
        description="Original additional-information value.",
    )
    price: StrictInt = Field(
        validation_alias="Price",
        serialization_alias="price",
        description="Original integer-valued fare; no currency is assigned.",
    )

    journey_date_parsed: date | None = Field(
        description="Parsed journey date; null when parsing fails or is missing."
    )
    journey_date_parse_failed: StrictBool
    departure_minutes_after_midnight: StrictInt | None = Field(
        description="Parsed departure time as minutes after midnight; nullable on failure."
    )
    departure_time_parse_failed: StrictBool
    arrival_contains_embedded_date: StrictBool
    duration_minutes: StrictInt | None = Field(
        description="Parsed duration in minutes; nullable on failure."
    )
    duration_parse_failed: StrictBool
    duration_over_24_hours: StrictBool
    route_or_stops_missing: StrictBool
    is_exact_duplicate_group_member: StrictBool
    price_tukey_iqr_outlier: StrictBool


class IndiaFareObservationFilter(PaginationRequest):
    """Filters for fare observations; arrival-date filtering is unsupported."""

    airline: StrictStr | None = Field(default=None, description="Exact airline label.")
    source: StrictStr | None = Field(default=None, description="Exact source label.")
    destination: StrictStr | None = Field(
        default=None,
        description="Exact destination label.",
    )
    route: StrictStr | None = Field(default=None, description="Exact original route.")
    total_stops: StrictStr | None = Field(
        default=None,
        description="Exact original total-stops label.",
    )
    journey_date_from: date | None = Field(
        default=None,
        description="Inclusive lower bound for the parsed journey date.",
    )
    journey_date_to: date | None = Field(
        default=None,
        description="Inclusive upper bound for the parsed journey date.",
    )
    price_min: StrictInt | None = Field(
        default=None,
        ge=0,
        description="Inclusive lower bound for the integer fare value.",
    )
    price_max: StrictInt | None = Field(
        default=None,
        ge=0,
        description="Inclusive upper bound for the integer fare value.",
    )
    price_tukey_iqr_outlier: StrictBool | None = Field(
        default=None,
        description="Filter by the processed Tukey-IQR outlier indicator.",
    )

    @model_validator(mode="after")
    def validate_filter_bounds(self) -> IndiaFareObservationFilter:
        if (
            self.journey_date_from is not None
            and self.journey_date_to is not None
            and self.journey_date_from > self.journey_date_to
        ):
            raise ValueError("journey_date_from must be on or before journey_date_to.")
        if (
            self.price_min is not None
            and self.price_max is not None
            and self.price_min > self.price_max
        ):
            raise ValueError("price_min must be less than or equal to price_max.")
        return self


class IndiaFareOriginalMissingCounts(SchemaModel):
    """Per-source-column missing-value counts from the India metadata."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    airline: NonNegativeCount = Field(
        validation_alias="Airline",
        serialization_alias="airline",
    )
    date_of_journey: NonNegativeCount = Field(
        validation_alias="Date_of_Journey",
        serialization_alias="date_of_journey",
    )
    source: NonNegativeCount = Field(
        validation_alias="Source",
        serialization_alias="source",
    )
    destination: NonNegativeCount = Field(
        validation_alias="Destination",
        serialization_alias="destination",
    )
    route: NonNegativeCount = Field(
        validation_alias="Route",
        serialization_alias="route",
    )
    dep_time: NonNegativeCount = Field(
        validation_alias="Dep_Time",
        serialization_alias="dep_time",
    )
    arrival_time: NonNegativeCount = Field(
        validation_alias="Arrival_Time",
        serialization_alias="arrival_time",
    )
    duration: NonNegativeCount = Field(
        validation_alias="Duration",
        serialization_alias="duration",
    )
    total_stops: NonNegativeCount = Field(
        validation_alias="Total_Stops",
        serialization_alias="total_stops",
    )
    additional_info: NonNegativeCount = Field(
        validation_alias="Additional_Info",
        serialization_alias="additional_info",
    )
    price: NonNegativeCount = Field(
        validation_alias="Price",
        serialization_alias="price",
    )


class IndiaFareQualityFlagCounts(SchemaModel):
    """Counts for the eight quality flags generated by fare processing."""

    journey_date_parse_failed: NonNegativeCount
    departure_time_parse_failed: NonNegativeCount
    arrival_contains_embedded_date: NonNegativeCount
    duration_parse_failed: NonNegativeCount
    duration_over_24_hours: NonNegativeCount
    route_or_stops_missing: NonNegativeCount
    is_exact_duplicate_group_member: NonNegativeCount
    price_tukey_iqr_outlier: NonNegativeCount


class IndiaFareDataQualitySummary(SchemaModel):
    """Supported India fare record, source-missingness, and flag counts."""

    source_record_count: NonNegativeCount
    processed_record_count: NonNegativeCount
    original_missing_value_counts: IndiaFareOriginalMissingCounts
    quality_flag_counts: IndiaFareQualityFlagCounts