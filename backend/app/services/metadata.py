import json
from pathlib import Path
from typing import cast

from app.shared.errors import DatasetMetadataUnavailableError


def _remove_internal_metadata(value: object) -> object:
    if isinstance(value, dict):
        public_metadata = {}
        for key, item in value.items():
            normalized_key = key.casefold()
            if "source_row_number" in normalized_key or "path" in normalized_key:
                continue
            if normalized_key.startswith("lineage_column") and item == "source_row_number":
                continue
            public_metadata[key] = _remove_internal_metadata(item)
        return public_metadata

    if isinstance(value, list):
        return [
            _remove_internal_metadata(item)
            for item in value
            if item != "source_row_number"
        ]

    return value


def read_dataset_metadata(
    metadata_path: Path,
    *,
    dataset_id: str,
    dataset_name: str,
) -> dict[str, object]:
    try:
        with metadata_path.open(encoding="utf-8") as metadata_file:
            metadata = json.load(metadata_file)
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise DatasetMetadataUnavailableError(dataset_name) from error

    if not isinstance(metadata, dict) or metadata.get("dataset_id") != dataset_id:
        raise DatasetMetadataUnavailableError(dataset_name)

    return cast(dict[str, object], _remove_internal_metadata(metadata))
