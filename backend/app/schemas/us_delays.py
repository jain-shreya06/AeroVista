from __future__ import annotations

from collections.abc import Mapping
from typing import Annotated

from pydantic import (
    Field,
    StrictBool,
    StrictFloat,
    StrictInt,
    StrictStr,
    field_validator,
    model_validator,
)

from .common import PaginationRequest, SchemaModel

MonthNumber = Annotated[StrictInt, Field(ge=1, le=12)]
OperationalValue = Annotated[StrictFloat, Field(allow_inf_nan=False)]
NonNegativeCount = Annotated[StrictInt, Field(ge=0)]


class USDelayObservation(SchemaModel):
    """One carrier-airport-month aggregate, not an individual-flight record.

    Operational values preserve fractional numbers and remain null when absent.
    The dataset does not establish delay units.
    """

    year: StrictInt = Field(description="Reporting year for the aggregate.")
    month: MonthNumber = Field(description="Reporting month, from 1 through 12.")
    carrier: StrictStr = Field(description="Carrier code.")
    carrier_name: StrictStr = Field(description="Carrier display name.")
    airport: StrictStr = Field(description="Airport code.")
    airport_name: StrictStr = Field(description="Airport display name.")
    arr_flights: OperationalValue | None = Field(
        description="Arrival-flight aggregate; source nulls remain null."
    )
    arr_del15: OperationalValue | None = Field(
        description="Arrivals reported as delayed at least 15 minutes; nullable source value."
    )
    carrier_ct: OperationalValue | None = Field(
        description="Carrier-attributed delay count aggregate; nullable source value."
    )
    weather_ct: OperationalValue | None = Field(
        description="Weather-attributed delay count aggregate; nullable source value."
    )
    nas_ct: OperationalValue | None = Field(
        description="National aviation system delay count aggregate; nullable source value."
    )
    security_ct: OperationalValue | None = Field(
        description="Security-attributed delay count aggregate; nullable source value."
    )
    late_aircraft_ct: OperationalValue | None = Field(
        description="Late-aircraft delay count aggregate; nullable source value."
    )
    arr_cancelled: OperationalValue | None = Field(
        description="Cancelled-arrival aggregate; nullable source value."
    )
    arr_diverted: OperationalValue | None = Field(
        description="Diverted-arrival aggregate; nullable source value."
    )
    arr_delay: OperationalValue | None = Field(
        description="Arrival-delay aggregate; unit is not assumed."
    )
    carrier_delay: OperationalValue | None = Field(
        description="Carrier-attributed delay aggregate; unit is not assumed."
    )
    weather_delay: OperationalValue | None = Field(
        description="Weather-attributed delay aggregate; unit is not assumed."
    )
    nas_delay: OperationalValue | None = Field(
        description="National aviation system delay aggregate; unit is not assumed."
    )
    security_delay: OperationalValue | None = Field(
        description="Security-attributed delay aggregate; unit is not assumed."
    )
    late_aircraft_delay: OperationalValue | None = Field(
        description="Late-aircraft delay aggregate; unit is not assumed."
    )
    all_operational_fields_missing: StrictBool
    operational_missing_field_count: NonNegativeCount = Field(le=15)


class USDelayObservationFilter(PaginationRequest):
    """Filters carrier-airport-month aggregate observations."""

    year_from: StrictInt | None = Field(
        default=None,
        ge=1,
        description="Inclusive lower bound for the reporting year.",
    )
    year_to: StrictInt | None = Field(
        default=None,
        ge=1,
        description="Inclusive upper bound for the reporting year.",
    )
    month: MonthNumber | None = Field(
        default=None,
        description="Reporting month, from 1 through 12.",
    )
    carrier: StrictStr | None = Field(default=None, description="Exact carrier code.")
    airport: StrictStr | None = Field(default=None, description="Exact airport code.")
    all_operational_fields_missing: StrictBool | None = Field(
        default=None,
        description="Filter by the processed operational-missingness indicator.",
    )

    @model_validator(mode="after")
    def validate_year_bounds(self) -> USDelayObservationFilter:
        if (
            self.year_from is not None
            and self.year_to is not None
            and self.year_from > self.year_to
        ):
            raise ValueError("year_from must be less than or equal to year_to.")
        return self


class USOperationalMissingnessSummary(SchemaModel):
    """Supported counts describing missing operational values in US aggregates."""

    all_operational_fields_missing_records: NonNegativeCount
    partially_missing_operational_records: NonNegativeCount
    operational_missing_field_count_distribution: dict[int, NonNegativeCount] = Field(
        description=(
            "Record counts keyed by number of missing operational fields; "
            "the processed dataset has 15 operational fields."
        ),
        json_schema_extra={
            "propertyNames": {"pattern": "^(?:[0-9]|1[0-5])$"},
        },
    )

    @field_validator("operational_missing_field_count_distribution", mode="before")
    @classmethod
    def validate_missing_field_count_keys(cls, value: object) -> object:
        if not isinstance(value, Mapping):
            return value
        for key in value:
            if isinstance(key, bool):
                raise ValueError("missing-field count keys must be integers from 0 to 15.")
            if isinstance(key, int):
                count = key
            elif isinstance(key, str) and key.isascii() and key.isdecimal():
                count = int(key)
                if str(count) != key:
                    raise ValueError("missing-field count keys must use canonical integers.")
            else:
                raise ValueError("missing-field count keys must be integers from 0 to 15.")
            if not 0 <= count <= 15:
                raise ValueError("missing-field count keys must be between 0 and 15.")
        return value