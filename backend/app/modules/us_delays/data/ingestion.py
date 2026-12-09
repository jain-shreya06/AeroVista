from __future__ import annotations

import csv
import hashlib
import math
from dataclasses import dataclass
from io import BytesIO, TextIOWrapper
from pathlib import Path

import pandas as pd
from pandas.api.types import (
    is_bool_dtype,
    is_integer_dtype,
    is_numeric_dtype,
    is_string_dtype,
)

DATASET_ID = "us_delays"
EXPECTED_ROW_COUNT = 12_373
EXPECTED_ALL_OPERATIONAL_MISSING_COUNT = 18
EXPECTED_COLUMNS = (
    "year",
    "month",
    "carrier",
    "carrier_name",
    "airport",
    "airport_name",
    "arr_flights",
    "arr_del15",
    "carrier_ct",
    "weather_ct",
    "nas_ct",
    "security_ct",
    "late_aircraft_ct",
    "arr_cancelled",
    "arr_diverted",
    "arr_delay",
    "carrier_delay",
    "weather_delay",
    "nas_delay",
    "security_delay",
    "late_aircraft_delay",
)
TEXT_COLUMNS = ("carrier", "carrier_name", "airport", "airport_name")
INTEGER_COLUMNS = ("year", "month")
OPERATIONAL_NUMERIC_COLUMNS = EXPECTED_COLUMNS[6:]
PROJECT_ROOT_MARKER = Path("backend") / "pyproject.toml"
DATASET_RELATIVE_PATH = (
    Path("data") / "raw" / "us_delays" / "Airline_Delay_Cause.csv"
)


class USDelayIngestionError(RuntimeError):
    """Raised when the US delay source cannot be read or parsed."""


class USDelaySchemaError(ValueError):
    """Raised when the US delay source violates its expected schema."""


@dataclass(frozen=True)
class USDelayIngestionResult:
    dataset_id: str
    source_path: Path
    source_filename: str
    sha256: str
    data: pd.DataFrame
    source_row_numbers: tuple[int, ...]
    missing_counts: dict[str, int]
    column_dtypes: dict[str, str]
    reporting_years: tuple[int, ...]
    reporting_months: tuple[int, ...]
    all_operational_fields_missing_records: int
    partially_missing_operational_records: int
    exact_duplicate_row_count: int
    fractional_numeric_value_counts: dict[str, int]


def _find_project_root() -> Path:
    module_path = Path(__file__).resolve()
    for ancestor in module_path.parents:
        if (ancestor / PROJECT_ROOT_MARKER).is_file():
            return ancestor
    raise FileNotFoundError(
        "Could not locate the AeroVista project root from "
        f"{module_path}; expected {PROJECT_ROOT_MARKER} in an ancestor."
    )


def resolve_us_delay_csv_path(source_path: Path | None = None) -> Path:
    """Resolve the default project-relative CSV path or an explicit source path."""
    if source_path is not None:
        return source_path.expanduser().resolve()
    return (_find_project_root() / DATASET_RELATIVE_PATH).resolve()


def _read_source_row_numbers(source_bytes: bytes) -> tuple[int, ...]:
    """Return physical CSV line numbers, rejecting ambiguous record layouts."""
    text_stream = TextIOWrapper(
        BytesIO(source_bytes),
        encoding="utf-8-sig",
        newline="",
    )
    try:
        reader = csv.reader(text_stream)
        header = next(reader)
        if tuple(header) != EXPECTED_COLUMNS:
            raise USDelaySchemaError(
                "US delay CSV header does not match the expected names and order. "
                f"Expected {EXPECTED_COLUMNS}; found {tuple(header)}."
            )

        source_row_numbers: list[int] = []
        previous_line_number = reader.line_num
        for record_number, row in enumerate(reader, start=1):
            current_line_number = reader.line_num
            if not row:
                raise USDelaySchemaError(
                    "Blank CSV records prevent reliable source-row mapping "
                    f"(physical line {current_line_number})."
                )
            if current_line_number - previous_line_number != 1:
                raise USDelaySchemaError(
                    "Multiline CSV records prevent reliable source-row mapping "
                    f"(record {record_number}, ending at physical line "
                    f"{current_line_number})."
                )
            if len(row) != len(EXPECTED_COLUMNS):
                raise USDelaySchemaError(
                    f"CSV record {record_number} has {len(row)} fields; "
                    f"expected {len(EXPECTED_COLUMNS)}."
                )
            source_row_numbers.append(current_line_number)
            previous_line_number = current_line_number
    except StopIteration as exc:
        raise USDelaySchemaError("US delay CSV contains no header row.") from exc
    except (csv.Error, UnicodeDecodeError) as exc:
        raise USDelayIngestionError(
            f"Unable to read US delay CSV record boundaries: {exc}"
        ) from exc
    finally:
        text_stream.close()

    return tuple(source_row_numbers)


def validate_us_delay_frame(frame: pd.DataFrame) -> dict[str, int]:
    """Validate schema, dtypes, reporting period, and known missingness profile."""
    if len(frame.columns) != len(EXPECTED_COLUMNS):
        raise USDelaySchemaError(
            f"Expected {len(EXPECTED_COLUMNS)} columns; found {len(frame.columns)}."
        )

    actual_columns = tuple(frame.columns)
    if actual_columns != EXPECTED_COLUMNS:
        raise USDelaySchemaError(
            "US delay columns do not match the expected names and order. "
            f"Expected {EXPECTED_COLUMNS}; found {actual_columns}."
        )

    if frame.empty:
        raise USDelaySchemaError("US delay CSV contains no data records.")
    if len(frame) != EXPECTED_ROW_COUNT:
        raise USDelaySchemaError(
            f"Expected {EXPECTED_ROW_COUNT:,} data records; found {len(frame):,}."
        )

    for column in TEXT_COLUMNS:
        series = frame[column]
        if not is_string_dtype(series.dtype):
            raise USDelaySchemaError(
                f"Expected text values in {column!r}; loaded dtype is "
                f"{series.dtype}."
            )
        non_text_positions = [
            position
            for position, value in enumerate(series.array)
            if not pd.isna(value) and not isinstance(value, str)
        ]
        if non_text_positions:
            csv_rows = [position + 2 for position in non_text_positions[:10]]
            raise USDelaySchemaError(
                f"Column {column!r} contains non-text values at CSV row(s) "
                f"{csv_rows}."
            )

    for column in INTEGER_COLUMNS:
        series = frame[column]
        if is_bool_dtype(series.dtype) or not is_integer_dtype(series.dtype):
            raise USDelaySchemaError(
                f"Column {column!r} must contain integer-valued numeric data; "
                f"loaded dtype is {series.dtype}."
            )
        missing_positions = [
            position
            for position, value in enumerate(series.array)
            if pd.isna(value)
        ]
        if missing_positions:
            csv_rows = [position + 2 for position in missing_positions[:10]]
            raise USDelaySchemaError(
                f"Column {column!r} contains missing values at CSV row(s) "
                f"{csv_rows}."
            )

    for column in OPERATIONAL_NUMERIC_COLUMNS:
        series = frame[column]
        if is_bool_dtype(series.dtype) or not is_numeric_dtype(series.dtype):
            raise USDelaySchemaError(
                f"Column {column!r} must contain numeric values; "
                f"loaded dtype is {series.dtype}."
            )
        non_finite_positions: list[int] = []
        for position, value in enumerate(series.array):
            if pd.isna(value):
                continue
            try:
                finite = math.isfinite(value)
            except (OverflowError, TypeError, ValueError):
                finite = False
            if not finite:
                non_finite_positions.append(position)
        if non_finite_positions:
            csv_rows = [position + 2 for position in non_finite_positions[:10]]
            raise USDelaySchemaError(
                f"Column {column!r} contains non-finite numeric values at "
                f"CSV row(s) {csv_rows}."
            )

    year_values = tuple(sorted(int(value) for value in frame["year"].unique()))
    month_values = tuple(sorted(int(value) for value in frame["month"].unique()))
    if year_values != (2023,) or month_values != tuple(range(1, 9)):
        raise USDelaySchemaError(
            "Expected reporting coverage for January-August 2023; "
            f"found years {year_values} and months {month_values}."
        )

    missing_counts = {
        column: int(frame[column].isna().sum()) for column in EXPECTED_COLUMNS
    }
    expected_missing_counts = {
        column: (
            EXPECTED_ALL_OPERATIONAL_MISSING_COUNT
            if column in OPERATIONAL_NUMERIC_COLUMNS
            else 0
        )
        for column in EXPECTED_COLUMNS
    }
    if missing_counts != expected_missing_counts:
        raise USDelaySchemaError(
            "Unexpected missing-value profile. "
            f"Expected {expected_missing_counts}; found {missing_counts}."
        )

    operational_missing = frame[list(OPERATIONAL_NUMERIC_COLUMNS)].isna()
    all_missing_rows = operational_missing.all(axis=1)
    any_missing_rows = operational_missing.any(axis=1)
    all_missing_count = int(all_missing_rows.sum())
    partial_missing_count = int((any_missing_rows & ~all_missing_rows).sum())
    if all_missing_count != EXPECTED_ALL_OPERATIONAL_MISSING_COUNT:
        raise USDelaySchemaError(
            "Expected "
            f"{EXPECTED_ALL_OPERATIONAL_MISSING_COUNT} records with all "
            f"operational fields missing; found {all_missing_count}."
        )
    if partial_missing_count:
        positions = [
            position + 2
            for position, is_partial in enumerate(
                (any_missing_rows & ~all_missing_rows).tolist()
            )
            if is_partial
        ]
        raise USDelaySchemaError(
            "Partial operational missingness is not expected; "
            f"CSV row(s) {positions[:10]} contain only some missing fields."
        )

    exact_duplicate_count = int(frame.duplicated().sum())
    if exact_duplicate_count:
        raise USDelaySchemaError(
            "Expected no exact duplicate rows; found "
            f"{exact_duplicate_count} excess duplicate row(s)."
        )

    return missing_counts


def load_us_delay_csv(
    source_path: Path | None = None,
) -> USDelayIngestionResult:
    """Load and validate the original US delay CSV without cleaning its values."""
    resolved_path = resolve_us_delay_csv_path(source_path)
    if not resolved_path.is_file():
        raise FileNotFoundError(
            f"US delay CSV does not exist or is not a file: {resolved_path}"
        )

    try:
        source_bytes = resolved_path.read_bytes()
    except OSError as exc:
        raise USDelayIngestionError(
            f"Unable to read US delay CSV at {resolved_path}: {exc}"
        ) from exc

    try:
        frame = pd.read_csv(
            BytesIO(source_bytes),
            dtype={
                **{column: "string" for column in TEXT_COLUMNS},
                **{column: "Int64" for column in INTEGER_COLUMNS},
                **{column: "Float64" for column in OPERATIONAL_NUMERIC_COLUMNS},
            },
            keep_default_na=False,
            na_values=[""],
        )
    except (
        pd.errors.EmptyDataError,
        pd.errors.ParserError,
        UnicodeDecodeError,
        TypeError,
        ValueError,
    ) as exc:
        raise USDelayIngestionError(
            f"Unable to parse US delay CSV at {resolved_path}: {exc}"
        ) from exc

    source_row_numbers = _read_source_row_numbers(source_bytes)
    if len(source_row_numbers) != len(frame):
        raise USDelaySchemaError(
            "Pandas record count does not match CSV source-row count: "
            f"{len(frame)} versus {len(source_row_numbers)}."
        )

    missing_counts = validate_us_delay_frame(frame)
    frame.index = pd.Index(source_row_numbers, name="source_row_number")

    operational_missing = frame[list(OPERATIONAL_NUMERIC_COLUMNS)].isna()
    all_missing_count = int(operational_missing.all(axis=1).sum())
    partial_missing_count = int(
        (
            operational_missing.any(axis=1)
            & ~operational_missing.all(axis=1)
        ).sum()
    )
    fractional_value_counts = {
        column: int(((frame[column] % 1) != 0).fillna(False).sum())
        for column in OPERATIONAL_NUMERIC_COLUMNS
    }

    return USDelayIngestionResult(
        dataset_id=DATASET_ID,
        source_path=resolved_path,
        source_filename=resolved_path.name,
        sha256=hashlib.sha256(source_bytes).hexdigest(),
        data=frame,
        source_row_numbers=source_row_numbers,
        missing_counts=missing_counts,
        column_dtypes={column: str(dtype) for column, dtype in frame.dtypes.items()},
        reporting_years=tuple(
            sorted(int(value) for value in frame["year"].unique())
        ),
        reporting_months=tuple(
            sorted(int(value) for value in frame["month"].unique())
        ),
        all_operational_fields_missing_records=all_missing_count,
        partially_missing_operational_records=partial_missing_count,
        exact_duplicate_row_count=int(frame.duplicated().sum()),
        fractional_numeric_value_counts=fractional_value_counts,
    )
