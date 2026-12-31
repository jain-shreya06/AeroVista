from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from math import ceil
from pathlib import Path

from pydantic import ValidationError

from app.modules.india_fares.analytics.range_explorer import (
    InvalidSelectedBinError,
)
from app.modules.india_fares.analytics.scenarios import calculate_fare_scenarios
from app.modules.india_fares.data.discovery_repository import (
    IndiaFareDiscoveryRepository,
)
from app.schemas.common import PaginationMeta, PaginationRequest
from app.schemas.india_fares import (
    IndiaFareComparisonCriteria,
    IndiaFareComparisonData,
    IndiaFareDiscoverySummary,
    IndiaFareObservation,
    IndiaFareObservationFilter,
)
from app.services.metadata import read_dataset_metadata

_DEFAULT_METADATA_PATH = (
    Path(__file__).resolve().parents[3]
    / "data"
    / "metadata"
    / "india_fares"
    / "india_fares_metadata.json"
)


class _UnsetObservationLimit:
    pass


_UNSET_OBSERVATION_LIMIT = _UnsetObservationLimit()


class IndiaFareFilterValidationError(Exception):
    """Filter input failed the India fare query schema validation."""

    def __init__(self, validation_error: ValidationError) -> None:
        super().__init__("India fare discovery filters are invalid.")
        self.validation_error = validation_error


class IndiaFareComparisonValidationError(Exception):
    """Comparison criteria failed the India fare request schema validation."""

    def __init__(self, validation_error: ValidationError) -> None:
        super().__init__("India fare comparison criteria are invalid.")
        self.validation_error = validation_error


class IndiaFareIntelligenceValidationError(Exception):
    """An intelligence inspection value is invalid for its calculated cohort."""

    def __init__(self, *, field: str, value: object) -> None:
        super().__init__("The selected histogram bin does not identify a bin.")
        self.field = field
        self.value = value


class IndiaFareIntelligenceService:
    """Read-only application operations for India Fare Intelligence."""

    def __init__(self, metadata_path: Path | None = None) -> None:
        self._metadata_path = (
            _DEFAULT_METADATA_PATH if metadata_path is None else metadata_path
        )
        self._discovery_repository = IndiaFareDiscoveryRepository(
            metadata_path=self._metadata_path,
        )

    def get_dataset_metadata(self) -> dict[str, object]:
        return read_dataset_metadata(
            self._metadata_path,
            dataset_id="india_fares",
            dataset_name="India fare",
        )

    def compare_fares(
        self,
        *,
        source: str,
        destination: str,
        journey_date: date,
        total_stops: int,
    ) -> IndiaFareComparisonData:
        try:
            criteria = IndiaFareComparisonCriteria(
                source=source,
                destination=destination,
                journey_date=journey_date,
                total_stops=total_stops,
            )
        except ValidationError as error:
            raise IndiaFareComparisonValidationError(error) from error

        comparisons = self._discovery_repository.compare_fares(
            source=criteria.source,
            destination=criteria.destination,
            journey_date=criteria.journey_date,
            total_stops=criteria.total_stops,
        )
        return IndiaFareComparisonData(
            criteria=criteria,
            comparisons=comparisons,
        )

    def calculate_fare_intelligence(
        self,
        *,
        airline: str | None = None,
        source: str | None = None,
        destination: str | None = None,
        total_stops: int | None = None,
        journey_date_from: date | None = None,
        journey_date_to: date | None = None,
        price_min: int | None = None,
        price_max: int | None = None,
        duration_min: int | None = None,
        duration_max: int | None = None,
        inspect_scenario: str | None = None,
        inspect_bin: int | None = None,
        observation_limit: int | _UnsetObservationLimit = (
            _UNSET_OBSERVATION_LIMIT
        ),
    ) -> dict[str, object]:
        try:
            filter_request = IndiaFareObservationFilter(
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
        except ValidationError as error:
            raise IndiaFareFilterValidationError(error) from error

        cohort = self._discovery_repository.read_filtered_cohort(
            airline=filter_request.airline,
            source=filter_request.source,
            destination=filter_request.destination,
            total_stops=filter_request.total_stops,
            journey_date_from=filter_request.journey_date_from,
            journey_date_to=filter_request.journey_date_to,
            price_min=filter_request.price_min,
            price_max=filter_request.price_max,
            duration_min=filter_request.duration_min,
            duration_max=filter_request.duration_max,
        )
        prices = (observation["Price"] for observation in cohort)
        inspection_options: dict[str, object] = {
            "inspect_scenario": inspect_scenario,
            "inspect_bin": inspect_bin,
        }
        if observation_limit is not _UNSET_OBSERVATION_LIMIT:
            inspection_options["observation_limit"] = observation_limit
        try:
            return calculate_fare_scenarios(prices, **inspection_options)
        except InvalidSelectedBinError as error:
            raise IndiaFareIntelligenceValidationError(
                field="inspect_bin",
                value=inspect_bin,
            ) from error

    def discover_flights(
        self,
        *,
        page: int = 1,
        page_size: int = 50,
        airline: str | None = None,
        source: str | None = None,
        destination: str | None = None,
        total_stops: int | None = None,
        journey_date_from: date | None = None,
        journey_date_to: date | None = None,
        price_min: int | None = None,
        price_max: int | None = None,
        duration_min: int | None = None,
        duration_max: int | None = None,
        sort_by: str | None = None,
        sort_order: str | None = None,
    ) -> IndiaFareDiscoveryPage:
        try:
            filter_request = IndiaFareObservationFilter(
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
        except ValidationError as error:
            raise IndiaFareFilterValidationError(error) from error
        pagination_request = PaginationRequest(
            page=filter_request.page,
            page_size=filter_request.page_size,
        )
        offset = (pagination_request.page - 1) * pagination_request.page_size
        effective_sort_order = filter_request.sort_order
        if filter_request.sort_by is not None and effective_sort_order is None:
            effective_sort_order = "asc"
        records, total_records, summary_values = self._discovery_repository.read_page(
            offset=offset,
            limit=pagination_request.page_size,
            airline=filter_request.airline,
            source=filter_request.source,
            destination=filter_request.destination,
            total_stops=filter_request.total_stops,
            journey_date_from=filter_request.journey_date_from,
            journey_date_to=filter_request.journey_date_to,
            price_min=filter_request.price_min,
            price_max=filter_request.price_max,
            duration_min=filter_request.duration_min,
            duration_max=filter_request.duration_max,
            sort_by=filter_request.sort_by,
            sort_order=effective_sort_order,
        )
        total_pages = ceil(total_records / pagination_request.page_size)
        return IndiaFareDiscoveryPage(
            observations=tuple(
                IndiaFareObservation.model_validate(record) for record in records
            ),
            pagination=PaginationMeta(
                page=pagination_request.page,
                page_size=pagination_request.page_size,
                total_records=total_records,
                total_pages=total_pages,
            ),
            summary=IndiaFareDiscoverySummary.model_validate(summary_values),
        )


@dataclass(frozen=True)
class IndiaFareDiscoveryPage:
    """A typed page, pagination data, and complete-result summary."""

    observations: tuple[IndiaFareObservation, ...]
    pagination: PaginationMeta
    summary: IndiaFareDiscoverySummary
