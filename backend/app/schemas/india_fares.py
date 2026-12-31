from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from pydantic import (
    ConfigDict,
    Field,
    StrictBool,
    StrictFloat,
    StrictInt,
    StrictStr,
    ValidationInfo,
    field_validator,
    model_validator,
)

from .common import PaginationMeta, PaginationRequest, SchemaModel, SuccessResponse

NonNegativeCount = Annotated[StrictInt, Field(ge=0)]
IndiaFareSortField = Literal[
    "price",
    "journey_date_parsed",
    "duration_minutes",
    "departure_minutes_after_midnight",
    "total_stops",
    "airline",
    "source",
    "destination",
]
IndiaFareSortOrder = Literal["asc", "desc"]
IndiaFareComparisonStopCount = Annotated[StrictInt, Field(ge=0, le=4)]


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
    total_stops: NonNegativeCount | None = Field(
        default=None,
        description="Exact number of stops.",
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
    duration_min: NonNegativeCount | None = Field(
        default=None,
        description="Inclusive lower bound for parsed duration in minutes.",
    )
    duration_max: NonNegativeCount | None = Field(
        default=None,
        description="Inclusive upper bound for parsed duration in minutes.",
    )
    sort_by: IndiaFareSortField | None = Field(
        default=None,
        description="Field used to sort matching observations.",
    )
    sort_order: IndiaFareSortOrder | None = Field(
        default=None,
        description="Sort direction; requires sort_by.",
    )
    price_tukey_iqr_outlier: StrictBool | None = Field(
        default=None,
        description="Filter by the processed Tukey-IQR outlier indicator.",
    )

    @field_validator("journey_date_to")
    @classmethod
    def validate_journey_date_range(
        cls,
        value: date | None,
        info: ValidationInfo,
    ) -> date | None:
        journey_date_from = info.data.get("journey_date_from")
        if (
            value is not None
            and journey_date_from is not None
            and journey_date_from > value
        ):
            raise ValueError("journey_date_from must be on or before journey_date_to.")
        return value

    @field_validator("price_max")
    @classmethod
    def validate_price_range(
        cls,
        value: StrictInt | None,
        info: ValidationInfo,
    ) -> StrictInt | None:
        price_min = info.data.get("price_min")
        if value is not None and price_min is not None and price_min > value:
            raise ValueError("price_min must be less than or equal to price_max.")
        return value

    @field_validator("duration_max")
    @classmethod
    def validate_duration_range(
        cls,
        value: NonNegativeCount | None,
        info: ValidationInfo,
    ) -> NonNegativeCount | None:
        duration_min = info.data.get("duration_min")
        if value is not None and duration_min is not None and duration_min > value:
            raise ValueError("duration_min must be less than or equal to duration_max.")
        return value

    @field_validator("sort_order")
    @classmethod
    def validate_sort_order_requires_field(
        cls,
        value: IndiaFareSortOrder | None,
        info: ValidationInfo,
    ) -> IndiaFareSortOrder | None:
        if value is not None and info.data.get("sort_by") is None:
            raise ValueError("sort_order requires sort_by.")
        return value


class IndiaFareComparisonCriteria(SchemaModel):
    """Exact travel criteria used to select a historical fare cohort."""

    source: Annotated[StrictStr, Field(min_length=1)] = Field(
        description="Exact source city label.",
    )
    destination: Annotated[StrictStr, Field(min_length=1)] = Field(
        description="Exact destination city label.",
    )
    journey_date: date = Field(description="Parsed journey date to compare.")
    total_stops: IndiaFareComparisonStopCount = Field(
        description="Exact number of stops; supported values are 0 through 4.",
    )


class IndiaFareAirlineComparison(SchemaModel):
    """Descriptive fare statistics for one exact airline label."""

    model_config = ConfigDict(allow_inf_nan=False)

    airline: StrictStr = Field(description="Original airline label.")
    observation_count: NonNegativeCount = Field(
        description="Count of valid numeric fare observations, including duplicates."
    )
    price_min: StrictInt | None = Field(description="Minimum valid fare value.")
    price_max: StrictInt | None = Field(description="Maximum valid fare value.")
    price_mean: StrictFloat | None = Field(
        description="Mean valid fare value, rounded to two decimal places."
    )


class IndiaFareComparisonData(SchemaModel):
    """Request criteria and airline-level historical fare comparisons."""

    criteria: IndiaFareComparisonCriteria
    comparisons: list[IndiaFareAirlineComparison]


class IndiaFareComparisonResponse(SuccessResponse[IndiaFareComparisonData]):
    """Standard success envelope for India fare comparisons."""


class IndiaFareDiscoverySummary(SchemaModel):
    """Descriptive statistics for all observations matching a discovery query."""

    model_config = ConfigDict(allow_inf_nan=False)

    price_min: StrictInt | None = Field(description="Minimum valid fare value.")
    price_max: StrictInt | None = Field(description="Maximum valid fare value.")
    price_mean: StrictFloat | None = Field(
        description="Mean valid fare value, rounded to two decimal places."
    )
    duration_min_minutes: StrictInt | None = Field(
        description="Minimum valid flight duration in minutes."
    )
    duration_max_minutes: StrictInt | None = Field(
        description="Maximum valid flight duration in minutes."
    )
    duration_mean_minutes: StrictFloat | None = Field(
        description="Mean valid flight duration in minutes, rounded to two decimals."
    )


class IndiaFareDiscoveryMeta(SchemaModel):
    """Metadata returned with an India fare discovery result."""

    pagination: PaginationMeta
    summary: IndiaFareDiscoverySummary


class IndiaFareDiscoveryResponse(
    SuccessResponse[list[IndiaFareObservation]]
):
    """Success envelope for India fare discovery, including result summaries."""

    meta: IndiaFareDiscoveryMeta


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


FareNumber = StrictInt | StrictFloat
FareNumberOrNone = FareNumber | None
FareOutlierReason = Literal[
    "no_valid_observations",
    "insufficient_sample_size",
    "calculation_error",
]
FareEvidenceCategory = Literal[
    "No data",
    "Insufficient",
    "Very limited",
    "Limited",
    "Exploratory",
    "Moderate",
    "Stronger evidence",
]


class IndiaFareIntelligenceRequest(SchemaModel):
    """Exact filters and optional bounded histogram inspection controls."""

    airline: StrictStr | None = None
    source: StrictStr | None = None
    destination: StrictStr | None = None
    total_stops: NonNegativeCount | None = None
    journey_date_from: date | None = None
    journey_date_to: date | None = None
    price_min: Annotated[StrictInt, Field(ge=0)] | None = None
    price_max: Annotated[StrictInt, Field(ge=0)] | None = None
    duration_min: NonNegativeCount | None = None
    duration_max: NonNegativeCount | None = None
    inspect_scenario: Literal["original", "outlier_excluded"] | None = None
    inspect_bin: NonNegativeCount | None = None
    observation_limit: Annotated[StrictInt, Field(ge=1, le=100)] | None = None

    @model_validator(mode="after")
    def validate_filter_and_inspection_ranges(self) -> IndiaFareIntelligenceRequest:
        if (
            self.journey_date_from is not None
            and self.journey_date_to is not None
            and self.journey_date_from > self.journey_date_to
        ):
            raise ValueError(
                "journey_date_from must be on or before journey_date_to."
            )
        if (
            self.price_min is not None
            and self.price_max is not None
            and self.price_min > self.price_max
        ):
            raise ValueError("price_min must be less than or equal to price_max.")
        if (
            self.duration_min is not None
            and self.duration_max is not None
            and self.duration_min > self.duration_max
        ):
            raise ValueError(
                "duration_min must be less than or equal to duration_max."
            )
        if (self.inspect_scenario is None) != (self.inspect_bin is None):
            raise ValueError(
                "inspect_scenario and inspect_bin must be supplied together."
            )
        if "observation_limit" in self.model_fields_set:
            if self.observation_limit is None:
                raise ValueError(
                    "observation_limit must be between 1 and 100 when supplied."
                )
            if self.inspect_scenario is None:
                raise ValueError("observation_limit requires inspection.")
        return self


class _FareResultModel(SchemaModel):
    model_config = ConfigDict(allow_inf_nan=False)


class FareInputCounts(_FareResultModel):
    input_count: NonNegativeCount
    valid_original_count: NonNegativeCount
    missing_count: NonNegativeCount
    invalid_count: NonNegativeCount


class FareOutlierExclusion(_FareResultModel):
    source_scenario: Literal["original"]
    rule: Literal["Tukey 1.5 × IQR"]
    quartile_method: Literal["type_7"]
    analysis_available: StrictBool
    unavailability_reason: FareOutlierReason | None
    lower_fence: FareNumberOrNone
    upper_fence: FareNumberOrNone
    low_outlier_count: NonNegativeCount | None
    high_outlier_count: NonNegativeCount | None
    total_outlier_count: NonNegativeCount | None
    low_outlier_percentage: StrictFloat | None
    high_outlier_percentage: StrictFloat | None
    total_outlier_percentage: StrictFloat | None
    excluded_observation_count: NonNegativeCount
    cohort_status: Literal["applied", "not_applied"]
    cohort_reason: FareOutlierReason | None
    outlier_excluded_cohort_equals_original: StrictBool


class FareEvidenceQuality(_FareResultModel):
    category: FareEvidenceCategory
    valid_observation_count: NonNegativeCount
    basis: Literal["valid_observation_count"]


class FareDistribution(_FareResultModel):
    observation_count: NonNegativeCount
    price_min: NonNegativeCount | None
    price_max: NonNegativeCount | None
    price_mean: FareNumberOrNone
    price_median: FareNumberOrNone
    price_p5: FareNumberOrNone
    price_p10: FareNumberOrNone
    price_p25: FareNumberOrNone
    price_p75: FareNumberOrNone
    price_p90: FareNumberOrNone
    price_p95: FareNumberOrNone
    price_iqr: FareNumberOrNone


class FareVariability(_FareResultModel):
    observation_count: NonNegativeCount
    price_mean: FareNumberOrNone
    price_median: FareNumberOrNone
    price_variance: FareNumberOrNone
    price_standard_deviation: FareNumberOrNone
    price_coefficient_of_variation: FareNumberOrNone
    price_mean_minus_median: FareNumberOrNone
    price_q1: FareNumberOrNone
    price_q3: FareNumberOrNone
    price_iqr: FareNumberOrNone
    outlier_analysis_available: StrictBool
    outlier_lower_fence: FareNumberOrNone
    outlier_upper_fence: FareNumberOrNone
    low_outlier_count: NonNegativeCount | None
    high_outlier_count: NonNegativeCount | None
    total_outlier_count: NonNegativeCount | None
    low_outlier_percentage: StrictFloat | None
    high_outlier_percentage: StrictFloat | None
    total_outlier_percentage: StrictFloat | None
    outlier_analysis_unavailability_reason: FareOutlierReason | None
    outlier_scope: Literal["original_cohort"]


class FareHistogramBinning(_FareResultModel):
    method: Literal["empty", "single_value", "freedman_diaconis", "sturges"]
    bin_count: NonNegativeCount
    bin_width: FareNumberOrNone
    estimated_bin_width: StrictFloat | None


class FareUnavailableHistogramBinning(_FareResultModel):
    method: Literal["unavailable"]
    bin_count: NonNegativeCount
    bin_width: None
    estimated_bin_width: None


class FareHistogramBin(_FareResultModel):
    index: NonNegativeCount
    lower_bound: FareNumber
    upper_bound: FareNumber
    count: NonNegativeCount
    percentage: StrictFloat
    cumulative_count: NonNegativeCount
    cumulative_percentage: StrictFloat
    upper_inclusive: StrictBool


class FareHistogramInspection(_FareResultModel):
    bin_index: NonNegativeCount
    total_count: NonNegativeCount
    observations: list[NonNegativeCount]
    truncated: StrictBool


class FareRangeExplorerResult(_FareResultModel):
    scenario: Literal["original", "outlier_excluded"]
    source_observation_count: NonNegativeCount
    observation_count: NonNegativeCount
    excluded_outlier_count: NonNegativeCount
    outlier_analysis_available: StrictBool
    binning: FareHistogramBinning
    bins: list[FareHistogramBin]
    inspection: FareHistogramInspection | None


class FareRangeExplorerFallback(_FareResultModel):
    available: Literal[False]
    unavailability_reason: Literal[
        "numeric_representation_unavailable", "calculation_error"
    ]
    scenario: Literal["original", "outlier_excluded"]
    source_observation_count: NonNegativeCount
    observation_count: NonNegativeCount
    excluded_outlier_count: NonNegativeCount
    outlier_analysis_available: StrictBool
    binning: FareUnavailableHistogramBinning
    bins: list[FareHistogramBin]
    inspection: None

    @model_validator(mode="after")
    def validate_empty_fallback(self) -> FareRangeExplorerFallback:
        if self.bins:
            raise ValueError("fallback range results cannot contain bins.")
        return self


FareRangeExplorer = FareRangeExplorerResult | FareRangeExplorerFallback


class FareIntelligenceObservationCounts(_FareResultModel):
    input_count: NonNegativeCount
    valid_count: NonNegativeCount
    missing_count: NonNegativeCount
    invalid_count: NonNegativeCount
    excluded_count: NonNegativeCount


class FareMetricOutliers(_FareResultModel):
    available: StrictBool
    unavailability_reason: FareOutlierReason | None
    scope: Literal["original_cohort"]
    valid_observation_count: NonNegativeCount
    rule: Literal["Tukey 1.5 × IQR"]
    lower_fence: FareNumberOrNone
    upper_fence: FareNumberOrNone
    low_count: NonNegativeCount | None
    high_count: NonNegativeCount | None
    total_count: NonNegativeCount | None
    low_percentage: StrictFloat | None
    high_percentage: StrictFloat | None
    total_percentage: StrictFloat | None


class FareMetricMeanMedian(_FareResultModel):
    available: StrictBool
    unavailability_reason: Literal[
        "no_valid_observations", "calculation_error"
    ] | None
    mean: FareNumberOrNone
    median: FareNumberOrNone
    signed_difference: FareNumberOrNone
    absolute_difference: FareNumberOrNone
    difference_in_iqr_units: FareNumberOrNone
    assessment: Literal["not_classified"]


class FareMetricVariability(_FareResultModel):
    available: StrictBool
    unavailability_reason: Literal[
        "no_valid_observations", "calculation_error"
    ] | None
    variance: FareNumberOrNone
    standard_deviation: FareNumberOrNone
    coefficient_of_variation: FareNumberOrNone
    coefficient_of_variation_unavailability_reason: Literal[
        "no_valid_observations", "calculation_error", "non_positive_mean"
    ] | None
    iqr: FareNumberOrNone
    assessment: Literal["not_classified"]


class FareMetricConcentration(_FareResultModel):
    available: StrictBool
    unavailability_reason: Literal[
        "no_valid_observations", "calculation_error"
    ] | None
    method: Literal["exact_fare_hhi"]
    index: StrictFloat | None
    effective_distinct_fare_count: StrictFloat | None
    distinct_fare_count: NonNegativeCount
    largest_exact_fare_count: NonNegativeCount
    largest_exact_fare_percentage: StrictFloat | None
    assessment: Literal["not_classified"]


class FareIntelligenceMetrics(_FareResultModel):
    outliers: FareMetricOutliers
    mean_median: FareMetricMeanMedian
    variability: FareMetricVariability
    concentration: FareMetricConcentration


class FareEvidenceQualityInsightEvidence(_FareResultModel):
    valid_observation_count: NonNegativeCount
    category: FareEvidenceCategory
    basis: Literal["valid_observation_count"]


class FareDataQualityInsightEvidence(_FareResultModel):
    input_count: NonNegativeCount
    valid_count: NonNegativeCount
    missing_count: NonNegativeCount
    invalid_count: NonNegativeCount
    excluded_count: NonNegativeCount


class FareOutlierFindingEvidence(_FareResultModel):
    valid_observation_count: NonNegativeCount
    scope: Literal["original_cohort"]
    rule: Literal["Tukey 1.5 × IQR"]
    lower_fence: FareNumber
    upper_fence: FareNumber
    low_count: NonNegativeCount
    high_count: NonNegativeCount
    total_count: NonNegativeCount
    low_percentage: StrictFloat
    high_percentage: StrictFloat
    total_percentage: StrictFloat


class FareOutlierUnavailableEvidence(_FareResultModel):
    valid_observation_count: NonNegativeCount
    scope: Literal["original_cohort"]
    reason: FareOutlierReason
    rule: Literal["Tukey 1.5 × IQR"]


class FareMeanMedianDescriptiveEvidence(_FareResultModel):
    mean: FareNumber
    median: FareNumber
    signed_difference: FareNumber
    absolute_difference: FareNumber
    iqr: FareNumberOrNone
    difference_in_iqr_units: FareNumberOrNone
    normalization_unavailability_reason: Literal[
        "calculation_error", "zero_iqr"
    ] | None


class FareMeanMedianUnavailableEvidence(_FareResultModel):
    valid_observation_count: NonNegativeCount
    reason: Literal["no_valid_observations", "calculation_error"]


class FareVariabilityDescriptiveEvidence(_FareResultModel):
    valid_observation_count: NonNegativeCount
    variance: FareNumber
    standard_deviation: FareNumber
    coefficient_of_variation: FareNumberOrNone
    coefficient_of_variation_unavailability_reason: Literal[
        "no_valid_observations", "calculation_error", "non_positive_mean"
    ] | None
    iqr: FareNumberOrNone


class FareVariabilityUnavailableEvidence(_FareResultModel):
    valid_observation_count: NonNegativeCount
    reason: Literal["no_valid_observations", "calculation_error"]


class FareConcentrationDescriptiveEvidence(_FareResultModel):
    valid_observation_count: NonNegativeCount
    index: StrictFloat
    effective_distinct_fare_count: StrictFloat
    distinct_fare_count: NonNegativeCount
    largest_exact_fare_count: NonNegativeCount
    largest_exact_fare_percentage: StrictFloat


class FareConcentrationUnavailableEvidence(_FareResultModel):
    valid_observation_count: NonNegativeCount
    distinct_fare_count: NonNegativeCount
    largest_exact_fare_count: NonNegativeCount
    reason: Literal["no_valid_observations", "calculation_error"]


class FareEvidenceQualityInsight(_FareResultModel):
    code: Literal["evidence_quality"]
    status: Literal["descriptive"]
    message: StrictStr
    evidence: FareEvidenceQualityInsightEvidence


class FareDataQualityInsight(_FareResultModel):
    code: Literal["data_quality"]
    status: Literal["descriptive"]
    message: StrictStr
    evidence: FareDataQualityInsightEvidence


class FareOutliersInsight(_FareResultModel):
    code: Literal["outliers"]
    status: Literal["finding", "unavailable"]
    message: StrictStr
    evidence: FareOutlierFindingEvidence | FareOutlierUnavailableEvidence

    @model_validator(mode="after")
    def validate_status_evidence(self) -> FareOutliersInsight:
        if (self.status == "finding") != isinstance(
            self.evidence, FareOutlierFindingEvidence
        ):
            raise ValueError("outlier status does not match its evidence.")
        return self


class FareMeanMedianInsight(_FareResultModel):
    code: Literal["mean_median"]
    status: Literal["descriptive", "unavailable"]
    message: StrictStr
    evidence: FareMeanMedianDescriptiveEvidence | FareMeanMedianUnavailableEvidence

    @model_validator(mode="after")
    def validate_status_evidence(self) -> FareMeanMedianInsight:
        if (self.status == "descriptive") != isinstance(
            self.evidence, FareMeanMedianDescriptiveEvidence
        ):
            raise ValueError("mean-median status does not match its evidence.")
        return self


class FareVariabilityInsight(_FareResultModel):
    code: Literal["variability"]
    status: Literal["descriptive", "unavailable"]
    message: StrictStr
    evidence: (
        FareVariabilityDescriptiveEvidence | FareVariabilityUnavailableEvidence
    )

    @model_validator(mode="after")
    def validate_status_evidence(self) -> FareVariabilityInsight:
        if (self.status == "descriptive") != isinstance(
            self.evidence, FareVariabilityDescriptiveEvidence
        ):
            raise ValueError("variability status does not match its evidence.")
        return self


class FareConcentrationInsight(_FareResultModel):
    code: Literal["concentration"]
    status: Literal["descriptive", "unavailable"]
    message: StrictStr
    evidence: (
        FareConcentrationDescriptiveEvidence | FareConcentrationUnavailableEvidence
    )

    @model_validator(mode="after")
    def validate_status_evidence(self) -> FareConcentrationInsight:
        if (self.status == "descriptive") != isinstance(
            self.evidence, FareConcentrationDescriptiveEvidence
        ):
            raise ValueError("concentration status does not match its evidence.")
        return self


FareInsight = (
    FareEvidenceQualityInsight
    | FareDataQualityInsight
    | FareOutliersInsight
    | FareMeanMedianInsight
    | FareVariabilityInsight
    | FareConcentrationInsight
)


class FareIntelligenceResult(_FareResultModel):
    observation_counts: FareIntelligenceObservationCounts
    evidence_quality: FareEvidenceQuality
    metrics: FareIntelligenceMetrics
    insights: list[FareInsight]

    @model_validator(mode="after")
    def validate_insight_order(self) -> FareIntelligenceResult:
        expected_codes = [
            "evidence_quality",
            "data_quality",
            "outliers",
            "mean_median",
            "variability",
            "concentration",
        ]
        if [insight.code for insight in self.insights] != expected_codes:
            raise ValueError("insights must contain the six codes in output order.")
        return self


class FareScenario(_FareResultModel):
    observation_count: NonNegativeCount
    evidence_quality: FareEvidenceQuality
    distribution: FareDistribution
    variability: FareVariability
    range_explorer: FareRangeExplorer
    intelligence: FareIntelligenceResult


class FareScenarioResults(_FareResultModel):
    original: FareScenario
    outlier_excluded: FareScenario


class IndiaFareIntelligenceData(_FareResultModel):
    input_counts: FareInputCounts
    outlier_exclusion: FareOutlierExclusion
    scenarios: FareScenarioResults


class IndiaFareIntelligenceResponse(SuccessResponse[IndiaFareIntelligenceData]):
    """Standard success envelope for India Fare Intelligence."""