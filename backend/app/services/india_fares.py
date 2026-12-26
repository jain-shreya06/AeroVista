from pathlib import Path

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

    def get_dataset_metadata(self) -> dict[str, object]:
        return read_dataset_metadata(
            self._metadata_path,
            dataset_id="india_fares",
            dataset_name="India fare",
        )
