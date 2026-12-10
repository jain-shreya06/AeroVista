from __future__ import annotations

import hashlib
import json
import os
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from pandas.testing import assert_frame_equal

from ..processing.cleaning import clean_us_delay_data
from .ingestion import (
    DATASET_ID,
    EXPECTED_COLUMNS,
    OPERATIONAL_NUMERIC_COLUMNS,
    USDelayIngestionResult,
    load_us_delay_csv,
)

PROCESSING_VERSION = "1.0.0"
PROJECT_ROOT_MARKER = Path("backend") / "pyproject.toml"
PROCESSED_RELATIVE_PATH = (
    Path("data") / "processed" / "us_delays" / "us_delays_processed.parquet"
)
METADATA_RELATIVE_PATH = (
    Path("data") / "metadata" / "us_delays" / "us_delays_metadata.json"
)
QUALITY_INDICATOR_COLUMNS = (
    "all_operational_fields_missing",
    "operational_missing_field_count",
)
EXPECTED_PROCESSED_COLUMNS = (
    "source_row_number",
    *EXPECTED_COLUMNS,
    *QUALITY_INDICATOR_COLUMNS,
)


class USDelayProcessedDataError(RuntimeError):
    """Raised when US delay processed data cannot be generated or validated."""


@dataclass(frozen=True)
class USDelayProcessedDataResult:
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


def _count_fractional_values(frame: pd.DataFrame) -> dict[str, int]:
    return {
        column: int(((frame[column] % 1) != 0).fillna(False).sum())
        for column in OPERATIONAL_NUMERIC_COLUMNS
    }


def _prepare_output_frame(
    source: USDelayIngestionResult,
    cleaned: pd.DataFrame,
) -> pd.DataFrame:
    if len(cleaned) != len(source.data):
        raise USDelayProcessedDataError(
            "Cleaning changed the record count: "
            f"source has {len(source.data)}, processed has {len(cleaned)}."
        )
    if not cleaned.index.equals(source.data.index):
        raise USDelayProcessedDataError(
            "Cleaning changed source-row index values or row ordering."
        )
    expected_cleaned_columns = (
        *EXPECTED_COLUMNS,
        *QUALITY_INDICATOR_COLUMNS,
    )
    if tuple(cleaned.columns) != expected_cleaned_columns:
        raise USDelayProcessedDataError(
            "Cleaning output columns do not match the approved US delay schema "
            "and quality indicators."
        )
    try:
        assert_frame_equal(
            cleaned.loc[:, list(EXPECTED_COLUMNS)],
            source.data,
            check_dtype=True,
            check_exact=True,
            check_like=False,
        )
    except AssertionError as exc:
        raise USDelayProcessedDataError(
            "Cleaning changed original US delay source values or dtypes."
        ) from exc
    if len(source.source_row_numbers) != len(cleaned):
        raise USDelayProcessedDataError(
            "Ingestion source-row count does not match the cleaned record count."
        )
    if tuple(source.data.index) != source.source_row_numbers:
        raise USDelayProcessedDataError(
            "Ingestion source-row numbers do not match the source DataFrame index."
        )
    if "source_row_number" in cleaned.columns:
        raise USDelayProcessedDataError(
            "Cleaning output already contains a source_row_number column."
        )

    output = cleaned.copy(deep=True)
    output.insert(
        0,
        "source_row_number",
        pd.array(source.source_row_numbers, dtype="int64"),
    )
    output.index = pd.RangeIndex(len(output))
    if tuple(output.columns) != EXPECTED_PROCESSED_COLUMNS:
        raise USDelayProcessedDataError(
            "Processed output columns do not match the required 24-column order."
        )
    return output


def _validate_parquet_round_trip(
    expected: pd.DataFrame,
    actual: pd.DataFrame,
    source: USDelayIngestionResult,
) -> None:
    if actual.shape != (len(source.data), len(EXPECTED_PROCESSED_COLUMNS)):
        raise USDelayProcessedDataError(
            f"Parquet read-back has shape {actual.shape}; expected "
            f"({len(source.data)}, {len(EXPECTED_PROCESSED_COLUMNS)})."
        )
    if tuple(actual.columns) != EXPECTED_PROCESSED_COLUMNS:
        raise USDelayProcessedDataError(
            "Parquet read-back column names or order do not match the output."
        )

    actual_source_rows = tuple(
        int(value) for value in actual["source_row_number"].to_numpy()
    )
    if actual_source_rows != source.source_row_numbers:
        raise USDelayProcessedDataError(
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
        raise USDelayProcessedDataError(
            f"Parquet read-back differs from the in-memory processed data: {exc}"
        ) from exc

    source_missing_counts = {
        column: int(actual[column].isna().sum()) for column in EXPECTED_COLUMNS
    }
    if source_missing_counts != source.missing_counts:
        raise USDelayProcessedDataError(
            "Parquet read-back changed original missing values. "
            f"Expected {source.missing_counts}; found {source_missing_counts}."
        )

    expected_duplicate_count = int(source.data.duplicated().sum())
    actual_duplicate_count = int(actual[list(EXPECTED_COLUMNS)].duplicated().sum())
    if actual_duplicate_count != expected_duplicate_count:
        raise USDelayProcessedDataError(
            "Parquet read-back changed exact duplicate rows. "
            f"Expected {expected_duplicate_count}; found {actual_duplicate_count}."
        )

    operational_missing = actual[list(OPERATIONAL_NUMERIC_COLUMNS)].isna()
    all_missing_count = int(operational_missing.all(axis=1).sum())
    partial_missing_count = int(
        (
            operational_missing.any(axis=1)
            & ~operational_missing.all(axis=1)
        ).sum()
    )
    if all_missing_count != source.all_operational_fields_missing_records:
        raise USDelayProcessedDataError(
            "Parquet read-back changed the count of records with all "
            "operational fields missing."
        )
    if partial_missing_count != source.partially_missing_operational_records:
        raise USDelayProcessedDataError(
            "Parquet read-back changed the count of partially missing "
            "operational records."
        )

    fractional_counts = _count_fractional_values(actual)
    if fractional_counts != source.fractional_numeric_value_counts:
        raise USDelayProcessedDataError(
            "Parquet read-back changed fractional numeric values. "
            f"Expected counts {source.fractional_numeric_value_counts}; "
            f"found {fractional_counts}."
        )


def _build_metadata(
    source: USDelayIngestionResult,
    output: pd.DataFrame,
    parquet_path: Path,
) -> dict[str, Any]:
    source_record_count = len(source.data)
    processed_record_count = len(output)
    duplicate_count = int(source.data.duplicated().sum())
    if duplicate_count != source.exact_duplicate_row_count:
        raise USDelayProcessedDataError(
            "Ingestion duplicate count does not match the source DataFrame."
        )

    missing_count_distribution = {
        str(int(value)): int(count)
        for value, count in (
            output["operational_missing_field_count"]
            .value_counts()
            .sort_index()
            .items()
        )
    }
    all_missing_count = int(output["all_operational_fields_missing"].sum())
    source_row_numbers = output["source_row_number"]

    return {
        "dataset_id": DATASET_ID,
        "source_filename": source.source_filename,
        "source_sha256": source.sha256,
        "processing_version": PROCESSING_VERSION,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_record_count": source_record_count,
        "processed_record_count": processed_record_count,
        "original_source_column_count": len(EXPECTED_COLUMNS),
        "processed_column_count": len(output.columns),
        "original_source_columns": list(EXPECTED_COLUMNS),
        "derived_columns": list(QUALITY_INDICATOR_COLUMNS),
        "lineage_column": "source_row_number",
        "output_filename": parquet_path.name,
        "source_row_number_min": int(source_row_numbers.min()),
        "source_row_number_max": int(source_row_numbers.max()),
        "source_row_number_semantics": (
            "Physical CSV data row number, with the header at row 1; "
            "technical source locator, not a business identifier."
        ),
        "source_missing_value_counts": source.missing_counts,
        "original_column_dtypes": source.column_dtypes,
        "processed_column_dtypes": {
            column: str(output[column].dtype) for column in output.columns
        },
        "reporting_years": list(source.reporting_years),
        "reporting_months": list(source.reporting_months),
        "all_operational_fields_missing_records": all_missing_count,
        "partially_missing_operational_records": (
            source.partially_missing_operational_records
        ),
        "operational_missing_field_count_distribution": (
            missing_count_distribution
        ),
        "quality_indicator_counts": {
            "all_operational_fields_missing_true": all_missing_count,
            "all_operational_fields_missing_false": (
                processed_record_count - all_missing_count
            ),
            "operational_missing_field_count_distribution": (
                missing_count_distribution
            ),
        },
        "exact_duplicate_excess_row_count": duplicate_count,
        "exact_duplicate_rows_removed": 0,
        "fractional_value_counts_by_operational_field": (
            source.fractional_numeric_value_counts
        ),
        "data_handling": {
            "missing_values_imputed": False,
            "fractional_values_rounded_or_truncated": False,
            "source_records_deleted_or_deduplicated": False,
            "cause_counts_reconciled": False,
            "delay_units_assumed_or_inferred": False,
        },
        "dataset_scope": {
            "observation_grain": "carrier-airport-month aggregates",
            "individual_flight_records": False,
            "individual_flight_prediction_supported": False,
            "delay_units": "not assumed or inferred",
        },
    }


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
        error = USDelayProcessedDataError(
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
        prefix=".us_delays_processed_",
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
            raise USDelayProcessedDataError(
                f"Unable to serialize processed US delay Parquet data: {exc}"
            ) from exc
        raise
    return temporary_path


def _write_temporary_metadata(
    metadata: dict[str, Any],
    directory: Path,
) -> Path:
    file_descriptor, temporary_name = tempfile.mkstemp(
        prefix=".us_delays_metadata_",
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
            raise USDelayProcessedDataError(
                f"Unable to serialize US delay metadata JSON: {exc}"
            ) from exc
        raise
    return temporary_path


def _validate_metadata_round_trip(
    metadata_path: Path,
    expected: dict[str, Any],
    source: USDelayIngestionResult,
    output: pd.DataFrame,
) -> None:
    try:
        with metadata_path.open(encoding="utf-8") as file:
            actual = json.load(file)
    except (OSError, json.JSONDecodeError) as exc:
        raise USDelayProcessedDataError(
            f"Unable to read back temporary US delay metadata "
            f"{metadata_path}: {exc}"
        ) from exc

    if not isinstance(actual, dict):
        raise USDelayProcessedDataError(
            "US delay metadata JSON must contain a top-level object."
        )
    if actual != expected:
        raise USDelayProcessedDataError(
            "US delay metadata JSON read-back differs from the generated metadata."
        )
    if actual.get("dataset_id") != DATASET_ID:
        raise USDelayProcessedDataError(
            "US delay metadata has an unexpected dataset_id."
        )
    if actual.get("source_sha256") != source.sha256:
        raise USDelayProcessedDataError(
            "US delay metadata source hash does not match ingestion."
        )
    if actual.get("source_record_count") != len(source.data):
        raise USDelayProcessedDataError(
            "US delay metadata source count does not match ingestion."
        )
    if actual.get("processed_record_count") != len(output):
        raise USDelayProcessedDataError(
            "US delay metadata processed count does not match the output."
        )
    if actual.get("processed_column_count") != len(output.columns):
        raise USDelayProcessedDataError(
            "US delay metadata column count does not match the output."
        )


def _reserve_output_path(path: Path) -> None:
    try:
        file_descriptor = os.open(
            path,
            os.O_CREAT | os.O_EXCL | os.O_WRONLY,
            0o666,
        )
    except FileExistsError as exc:
        raise FileExistsError(
            f"Refusing to overwrite existing US delay output: {path}"
        ) from exc
    except OSError as exc:
        raise USDelayProcessedDataError(
            f"Unable to reserve US delay output path {path}: {exc}"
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
                raise USDelayProcessedDataError(
                    f"Unable to complete reservation for US delay output "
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
            raise USDelayProcessedDataError(
                f"Unable to publish US delay outputs: {exc}"
            ) from exc
        raise
    else:
        _cleanup_paths(
            [parquet_temp, metadata_temp],
            context="Temporary-file cleanup",
        )


def generate_us_delay_processed_data() -> USDelayProcessedDataResult:
    """Generate validated US delay Parquet data and metadata without overwrites."""
    project_root = _find_project_root()
    parquet_path = (project_root / PROCESSED_RELATIVE_PATH).resolve()
    metadata_path = (project_root / METADATA_RELATIVE_PATH).resolve()

    source = load_us_delay_csv()
    cleaned = clean_us_delay_data(source.data)
    output = _prepare_output_frame(source, cleaned)
    source_record_count = len(source.data)
    if len(output) != source_record_count:
        raise USDelayProcessedDataError(
            "Processed record count does not match the validated source count."
        )

    try:
        parquet_path.parent.mkdir(parents=True, exist_ok=True)
        metadata_path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise USDelayProcessedDataError(
            f"Unable to create US delay output directories: {exc}"
        ) from exc

    parquet_temp: Path | None = None
    metadata_temp: Path | None = None
    generation_error: BaseException | None = None
    try:
        parquet_temp = _write_temporary_parquet(output, parquet_path.parent)
        try:
            parquet_read_back = pd.read_parquet(parquet_temp, engine="pyarrow")
        except (OSError, ImportError, ValueError) as exc:
            raise USDelayProcessedDataError(
                f"Unable to read back temporary Parquet output "
                f"{parquet_temp}: {exc}"
            ) from exc
        _validate_parquet_round_trip(output, parquet_read_back, source)

        if hashlib.sha256(source.source_path.read_bytes()).hexdigest() != source.sha256:
            raise USDelayProcessedDataError(
                "The raw US delay CSV hash changed during processing."
            )

        metadata = _build_metadata(source, output, parquet_path)
        metadata_temp = _write_temporary_metadata(
            metadata,
            metadata_path.parent,
        )
        _validate_metadata_round_trip(metadata_temp, metadata, source, output)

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

    return USDelayProcessedDataResult(
        parquet_path=parquet_path,
        metadata_path=metadata_path,
        source_record_count=source_record_count,
        processed_record_count=len(output),
        metadata=metadata,
    )
