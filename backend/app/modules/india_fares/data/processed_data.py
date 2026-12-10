from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from pandas.testing import assert_frame_equal

from ..processing.cleaning import clean_india_fare_data
from .ingestion import (
    DATASET_ID,
    EXPECTED_COLUMNS,
    IndiaFareIngestionResult,
    load_india_fare_csv,
)

PROCESSING_VERSION = "1.0.0"
PROJECT_ROOT_MARKER = Path("backend") / "pyproject.toml"
PROCESSED_RELATIVE_PATH = (
    Path("data") / "processed" / "india_fares" / "india_fares_processed.parquet"
)
METADATA_RELATIVE_PATH = (
    Path("data") / "metadata" / "india_fares" / "india_fares_metadata.json"
)
QUALITY_FLAG_COLUMNS = (
    "journey_date_parse_failed",
    "departure_time_parse_failed",
    "arrival_contains_embedded_date",
    "duration_parse_failed",
    "duration_over_24_hours",
    "route_or_stops_missing",
    "is_exact_duplicate_group_member",
    "price_tukey_iqr_outlier",
)


class IndiaFareProcessedDataError(RuntimeError):
    """Raised when processed data cannot be generated or validated."""


@dataclass(frozen=True)
class IndiaFareProcessedDataResult:
    parquet_path: Path
    metadata_path: Path
    source_record_count: int
    processed_record_count: int
    metadata: dict[str, Any]


def _find_project_root() -> Path:
    module_path = Path(__file__).resolve()
    for ancestor in module_path.parents:
        if (ancestor / PROJECT_ROOT_MARKER).is_file():
            return ancestor
    raise FileNotFoundError(
        "Could not locate the AeroVista project root from "
        f"{module_path}; expected {PROJECT_ROOT_MARKER} in an ancestor."
    )


def _get_backend_project_version(project_root: Path) -> str | None:
    project_file = project_root / PROJECT_ROOT_MARKER
    try:
        import tomllib

        with project_file.open("rb") as file:
            project_configuration = tomllib.load(file)
    except (OSError, ValueError) as exc:
        raise IndiaFareProcessedDataError(
            f"Unable to read backend project version from {project_file}: {exc}"
        ) from exc

    version = project_configuration.get("project", {}).get("version")
    return version if isinstance(version, str) else None


def _prepare_output_frame(
    source: IndiaFareIngestionResult,
    cleaned: pd.DataFrame,
) -> pd.DataFrame:
    if len(cleaned) != len(source.data):
        raise IndiaFareProcessedDataError(
            "Cleaning changed the record count: "
            f"source has {len(source.data)}, processed has {len(cleaned)}."
        )
    if not cleaned.index.equals(source.data.index):
        raise IndiaFareProcessedDataError(
            "Cleaning changed source-row index values or row ordering."
        )
    if tuple(cleaned.columns[: len(EXPECTED_COLUMNS)]) != EXPECTED_COLUMNS:
        raise IndiaFareProcessedDataError(
            "Cleaning did not preserve the original source columns and order."
        )
    if "source_row_number" in cleaned.columns:
        raise IndiaFareProcessedDataError(
            "Cleaning output already contains a source_row_number column."
        )

    output = cleaned.copy(deep=True)
    output.insert(0, "source_row_number", source.data.index.to_numpy(copy=True))
    output.index = pd.RangeIndex(len(output))
    return output


def _validate_parquet_round_trip(
    expected: pd.DataFrame,
    actual: pd.DataFrame,
    source: IndiaFareIngestionResult,
) -> None:
    if len(actual) != len(source.data):
        raise IndiaFareProcessedDataError(
            f"Parquet read-back has {len(actual)} records; "
            f"expected {len(source.data)}."
        )
    if tuple(actual.columns) != tuple(expected.columns):
        raise IndiaFareProcessedDataError(
            "Parquet read-back column names or order do not match the output."
        )

    expected_rows = source.data.index.to_numpy()
    if not (actual["source_row_number"].to_numpy() == expected_rows).all():
        raise IndiaFareProcessedDataError(
            "Parquet read-back did not preserve source-row numbers and order."
        )

    try:
        assert_frame_equal(
            actual,
            expected,
            check_dtype=True,
            check_exact=True,
            check_like=False,
        )
    except AssertionError as exc:
        raise IndiaFareProcessedDataError(
            f"Parquet read-back differs from the in-memory processed data: {exc}"
        ) from exc

    original_missing_counts = {
        column: int(actual[column].isna().sum()) for column in EXPECTED_COLUMNS
    }
    if original_missing_counts != source.missing_counts:
        raise IndiaFareProcessedDataError(
            "Parquet read-back changed original missing values. "
            f"Expected {source.missing_counts}; found {original_missing_counts}."
        )

    expected_duplicate_count = int(
        source.data.duplicated(subset=list(EXPECTED_COLUMNS)).sum()
    )
    actual_duplicate_count = int(
        actual.duplicated(subset=list(EXPECTED_COLUMNS)).sum()
    )
    if actual_duplicate_count != expected_duplicate_count:
        raise IndiaFareProcessedDataError(
            "Parquet read-back changed exact duplicate occurrences. "
            f"Expected {expected_duplicate_count}; found {actual_duplicate_count}."
        )


def _cleanup_paths(
    paths: list[Path],
    *,
    context: str,
    original_error: BaseException | None = None,
) -> None:
    cleanup_errors: list[tuple[Path, BaseException]] = []
    for path in paths:
        try:
            path.unlink(missing_ok=True)
        except BaseException as exc:
            cleanup_errors.append((path, exc))

    if original_error is not None:
        for path, cleanup_error in cleanup_errors:
            original_error.add_note(
                f"Additionally, {context} could not remove {path}: "
                f"{cleanup_error}"
            )
        return

    if cleanup_errors:
        path, cleanup_error = cleanup_errors[0]
        error = IndiaFareProcessedDataError(
            f"{context} could not remove temporary path {path}: {cleanup_error}"
        )
        for extra_path, extra_error in cleanup_errors[1:]:
            error.add_note(
                f"Additional cleanup failure for {extra_path}: {extra_error}"
            )
        raise error from cleanup_error


def _remove_temp_after_failure(path: Path, original_error: BaseException) -> None:
    _cleanup_paths(
        [path],
        context="Temporary-file cleanup",
        original_error=original_error,
    )


def _write_temporary_parquet(frame: pd.DataFrame, directory: Path) -> Path:
    file_descriptor, temporary_name = tempfile.mkstemp(
        prefix=".india_fares_processed_",
        suffix=".parquet.tmp",
        dir=directory,
    )
    temporary_path = Path(temporary_name)
    try:
        os.close(file_descriptor)
        frame.to_parquet(temporary_path, engine="pyarrow", index=False)
    except BaseException as exc:
        _remove_temp_after_failure(temporary_path, exc)
        if isinstance(exc, Exception):
            raise IndiaFareProcessedDataError(
                f"Unable to serialize processed India fare Parquet data: {exc}"
            ) from exc
        raise
    return temporary_path


def _write_temporary_metadata(
    metadata: dict[str, Any],
    directory: Path,
) -> Path:
    file_descriptor, temporary_name = tempfile.mkstemp(
        prefix=".india_fares_metadata_",
        suffix=".json.tmp",
        dir=directory,
        text=True,
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(file_descriptor, "w", encoding="utf-8") as file:
            json.dump(metadata, file, indent=2, allow_nan=False)
            file.write("\n")
    except BaseException as exc:
        _remove_temp_after_failure(temporary_path, exc)
        if isinstance(exc, Exception):
            raise IndiaFareProcessedDataError(
                f"Unable to serialize India fare metadata JSON: {exc}"
            ) from exc
        raise
    return temporary_path


def _reserve_output_path(path: Path) -> None:
    try:
        file_descriptor = os.open(
            path,
            os.O_CREAT | os.O_EXCL | os.O_WRONLY,
            0o666,
        )
    except FileExistsError as exc:
        raise FileExistsError(
            f"Refusing to overwrite existing India fare output: {path}"
        ) from exc
    except OSError as exc:
        raise IndiaFareProcessedDataError(
            f"Unable to reserve India fare output path {path}: {exc}"
        ) from exc
    else:
        try:
            os.close(file_descriptor)
        except BaseException as exc:
            _cleanup_paths(
                [path],
                context="Output reservation cleanup",
                original_error=exc,
            )
            if isinstance(exc, Exception):
                raise IndiaFareProcessedDataError(
                    f"Unable to complete reservation for India fare output "
                    f"{path}: {exc}"
                ) from exc
            raise


def _publish_outputs(
    parquet_temp: Path,
    metadata_temp: Path,
    parquet_path: Path,
    metadata_path: Path,
) -> None:
    reserved_paths: list[Path] = []
    published_paths: list[Path] = []
    try:
        _reserve_output_path(parquet_path)
        reserved_paths.append(parquet_path)
        _reserve_output_path(metadata_path)
        reserved_paths.append(metadata_path)

        os.replace(parquet_temp, parquet_path)
        published_paths.append(parquet_path)
        os.replace(metadata_temp, metadata_path)
        published_paths.append(metadata_path)
    except BaseException as exc:
        output_paths_to_remove = published_paths + [
            reserved
            for reserved in reserved_paths
            if reserved not in published_paths
        ]
        _cleanup_paths(
            output_paths_to_remove,
            context="Output rollback",
            original_error=exc,
        )
        _cleanup_paths(
            [parquet_temp, metadata_temp],
            context="Temporary-file cleanup",
            original_error=exc,
        )
        if isinstance(exc, FileExistsError):
            raise
        if isinstance(exc, OSError):
            raise IndiaFareProcessedDataError(
                f"Unable to publish India fare outputs: {exc}"
            ) from exc
        raise
    else:
        _cleanup_paths(
            [parquet_temp, metadata_temp],
            context="Temporary-file cleanup",
        )


def generate_india_fare_processed_data() -> IndiaFareProcessedDataResult:
    """Generate validated Parquet data and provenance metadata without overwrites.

    Output directories are resolved from this module's project root. If either
    final output already exists, generation fails rather than overwriting it.
    """
    project_root = _find_project_root()
    parquet_path = (project_root / PROCESSED_RELATIVE_PATH).resolve()
    metadata_path = (project_root / METADATA_RELATIVE_PATH).resolve()

    source = load_india_fare_csv()
    cleaned = clean_india_fare_data(source.data)
    output_frame = _prepare_output_frame(source, cleaned)
    derived_columns = [
        column
        for column in cleaned.columns
        if column not in EXPECTED_COLUMNS
    ]

    missing_flags = [
        column for column in QUALITY_FLAG_COLUMNS if column not in output_frame
    ]
    if missing_flags:
        raise IndiaFareProcessedDataError(
            f"Cleaning output is missing expected quality flags: {missing_flags}."
        )

    try:
        parquet_path.parent.mkdir(parents=True, exist_ok=True)
        metadata_path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise IndiaFareProcessedDataError(
            f"Unable to create India fare output directories: {exc}"
        ) from exc

    parquet_temp: Path | None = None
    metadata_temp: Path | None = None
    generation_error: BaseException | None = None
    try:
        parquet_temp = _write_temporary_parquet(output_frame, parquet_path.parent)
        try:
            parquet_read_back = pd.read_parquet(parquet_temp, engine="pyarrow")
        except (OSError, ImportError, ValueError) as exc:
            raise IndiaFareProcessedDataError(
                f"Unable to read back temporary Parquet output "
                f"{parquet_temp}: {exc}"
            ) from exc
        _validate_parquet_round_trip(output_frame, parquet_read_back, source)

        generation_timestamp = datetime.now(timezone.utc).isoformat()
        quality_flag_counts = {
            column: int(output_frame[column].sum())
            for column in QUALITY_FLAG_COLUMNS
        }
        source_row_numbers = output_frame["source_row_number"]
        metadata: dict[str, Any] = {
            "dataset_id": DATASET_ID,
            "source_filename": source.source_filename,
            "source_sha256": source.sha256,
            "processing_version": PROCESSING_VERSION,
            "backend_project_version": _get_backend_project_version(project_root),
            "generated_at_utc": generation_timestamp,
            "source_record_count": len(source.data),
            "processed_record_count": len(output_frame),
            "output_filename": parquet_path.name,
            "source_row_number_min": int(source_row_numbers.min()),
            "source_row_number_max": int(source_row_numbers.max()),
            "original_missing_value_counts": source.missing_counts,
            "derived_fields": {
                column: str(output_frame[column].dtype)
                for column in derived_columns
            },
            "quality_flag_counts": quality_flag_counts,
        }
        metadata_temp = _write_temporary_metadata(
            metadata,
            metadata_path.parent,
        )
        _publish_outputs(
            parquet_temp,
            metadata_temp,
            parquet_path,
            metadata_path,
        )
        parquet_temp = None
        metadata_temp = None
    except BaseException as exc:
        generation_error = exc
        raise
    finally:
        remaining_temporary_paths = [
            path
            for path in (parquet_temp, metadata_temp)
            if path is not None
        ]
        _cleanup_paths(
            remaining_temporary_paths,
            context="Temporary-file cleanup",
            original_error=generation_error,
        )

    return IndiaFareProcessedDataResult(
        parquet_path=parquet_path,
        metadata_path=metadata_path,
        source_record_count=len(source.data),
        processed_record_count=len(output_frame),
        metadata=metadata,
    )
