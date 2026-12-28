from __future__ import annotations

from dataclasses import dataclass
from math import ceil
from pathlib import Path

from app.modules.india_fares.data.discovery_repository import (
    IndiaFareDiscoveryRepository,
)
from app.schemas.common import PaginationMeta, PaginationRequest
from app.schemas.india_fares import IndiaFareObservation
from app.services.metadata import read_dataset_metadata

_DEFAULT_METADATA_PATH = (
    Path(__file__).resolve().parents[3]
    / "data"
    / "metadata"
    / "india_fares"
    / "india_fares_metadata.json"
)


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

    def discover_flights(
        self,
        *,
        page: int = 1,
        page_size: int = 50,
    ) -> IndiaFareDiscoveryPage:
        pagination_request = PaginationRequest(page=page, page_size=page_size)
        offset = (pagination_request.page - 1) * pagination_request.page_size
        records, total_records = self._discovery_repository.read_page(
            offset=offset,
            limit=pagination_request.page_size,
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
        )


@dataclass(frozen=True)
class IndiaFareDiscoveryPage:
    """A typed page of historical observations and its shared pagination data."""

    observations: tuple[IndiaFareObservation, ...]
    pagination: PaginationMeta
