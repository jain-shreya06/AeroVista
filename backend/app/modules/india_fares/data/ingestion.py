from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

import pandas as pd
from pandas.api.types import is_bool_dtype, is_numeric_dtype, is_string_dtype

DATASET_ID = "india_fares"
EXPECTED_ROW_COUNT = 10_683
EXPECTED_COLUMNS = (
    "Airline",
    "Date_of_Journey",
    "Source",
    "Destination",
    "Route",
    "Dep_Time",
    "Arrival_Time",
    "Duration",
    "Total_Stops",
    "Additional_Info",
    "Price",
)
TEXT_COLUMNS = EXPECTED_COLUMNS[:-1]
EXPECTED_MISSING_COUNTS = {
    column: int(column in {"Route", "Total_Stops"}) for column in EXPECTED_COLUMNS
}
EXPECTED_MISSING_SOURCE_ROW = 9_041
PROJECT_ROOT_MARKER = Path("backend") / "pyproject.toml"
DATASET_RELATIVE_PATH = (
    Path("data") / "raw" / "india_fares" / "Airlines_Price.csv"
)


class IndiaFareIngestionError(RuntimeError):
    """Raised when the India fare source cannot be read."""


class IndiaFareSchemaError(ValueError):
    """Raised when the India fare source violates its expected schema."""


@dataclass(frozen=True)
class IndiaFareIngestionResult:
    dataset_id: str
    source_path: Path
    source_filename: str
    sha256: str
    missing_counts: dict[str, int]
    data: pd.DataFrame


def _find_project_root() -> Path:
    module_path = Path(__file__).resolve()
    for ancestor in module_path.parents:
        if (ancestor / PROJECT_ROOT_MARKER).is_file():
            return ancestor
    raise FileNotFoundError(
        "Could not locate the AeroVista project root from "
        f"{module_path}; expected {PROJECT_ROOT_MARKER} in an ancestor."
    )


def resolve_india_fare_csv_path(source_path: Path | None = None) -> Path:
    """Resolve the default project-relative CSV path or an explicit source path."""
    if source_path is not None:
        return source_path.expanduser().resolve()
    return (_find_project_root() / DATASET_RELATIVE_PATH).resolve()


def validate_india_fare_frame(frame: pd.DataFrame) -> dict[str, int]:
    """Validate schema, source dtypes, dimensions, and the known missing-value profile."""
    if len(frame.columns) != len(EXPECTED_COLUMNS):
        raise IndiaFareSchemaError(
            f"Expected {len(EXPECTED_COLUMNS)} columns; found {len(frame.columns)}."
        )

    actual_columns = tuple(frame.columns)
    if actual_columns != EXPECTED_COLUMNS:
        raise IndiaFareSchemaError(
            "India fare columns do not match the expected names and order. "
            f"Expected {EXPECTED_COLUMNS}; found {actual_columns}."
        )

    if frame.empty:
        raise IndiaFareSchemaError("India fare CSV contains no data records.")

    if len(frame) != EXPECTED_ROW_COUNT:
        raise IndiaFareSchemaError(
            f"Expected {EXPECTED_ROW_COUNT:,} data records; found {len(frame):,}."
        )

    for column in TEXT_COLUMNS:
        series = frame[column]
        if not is_string_dtype(series.dtype):
            raise IndiaFareSchemaError(
                f"Expected text-like values in {column!r}; "
                f"loaded dtype is {series.dtype}."
            )
        non_text_positions = [
            position
            for position, value in enumerate(series.array)
            if not pd.isna(value) and not isinstance(value, str)
        ]
        if non_text_positions:
            csv_rows = [position + 2 for position in non_text_positions[:10]]
            raise IndiaFareSchemaError(
                f"Column {column!r} contains non-text values at CSV row(s) "
                f"{csv_rows}."
            )

    price = frame["Price"]
    if is_bool_dtype(price.dtype):
        raise IndiaFareSchemaError(
            "Column 'Price' must contain numeric values, not booleans."
        )

    if not is_numeric_dtype(price.dtype):
        converted = pd.to_numeric(price, errors="coerce")
        invalid_positions = [
            position
            for position, (original, numeric) in enumerate(
                zip(price.array, converted.array)
            )
            if not pd.isna(original) and pd.isna(numeric)
        ]
        if invalid_positions:
            csv_rows = [position + 2 for position in invalid_positions[:10]]
            raise IndiaFareSchemaError(
                "Column 'Price' contains non-numeric values at CSV row(s) "
                f"{csv_rows}; loaded dtype is {price.dtype}."
            )
        raise IndiaFareSchemaError(
            "Column 'Price' must load as a numeric dtype; "
            f"loaded dtype is {price.dtype}."
        )

    non_finite_positions: list[int] = []
    for position, value in enumerate(price.array):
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
        raise IndiaFareSchemaError(
            f"Column 'Price' contains non-finite numeric values at CSV row(s) "
            f"{csv_rows}."
        )

    fractional_positions = [
        position
        for position, value in enumerate(price.array)
        if not pd.isna(value) and value % 1 != 0
    ]
    if fractional_positions:
        csv_rows = [position + 2 for position in fractional_positions[:10]]
        raise IndiaFareSchemaError(
            "Column 'Price' contains fractional values; expected "
            f"integer-valued numeric observations at CSV row(s) {csv_rows}."
        )

    missing_counts = {
        column: int(frame[column].isna().sum()) for column in EXPECTED_COLUMNS
    }
    if missing_counts != EXPECTED_MISSING_COUNTS:
        missing_rows = [
            position + 2
            for position, has_missing in enumerate(
                frame.isna().any(axis=1).tolist()
            )
            if has_missing
        ]
        raise IndiaFareSchemaError(
            "Unexpected missing-value profile. "
            f"Expected {EXPECTED_MISSING_COUNTS}; found {missing_counts}. "
            f"CSV row(s) with missing values: {missing_rows}."
        )

    route_and_stops_missing = (
        frame["Route"].isna() & frame["Total_Stops"].isna()
    ).tolist()
    rows_with_missing = frame.isna().any(axis=1).tolist()
    missing_source_rows = [
        position + 2
        for position, has_missing in enumerate(rows_with_missing)
        if has_missing
    ]
    if (
        route_and_stops_missing != rows_with_missing
        or missing_source_rows != [EXPECTED_MISSING_SOURCE_ROW]
    ):
        raise IndiaFareSchemaError(
            "The known missing Route/Total_Stops values must occur together "
            f"on CSV row {EXPECTED_MISSING_SOURCE_ROW}; found missing values "
            f"on CSV row(s) {missing_source_rows}."
        )

    return missing_counts


def load_india_fare_csv(
    source_path: Path | None = None,
) -> IndiaFareIngestionResult:
    """Load and validate the original India fare CSV without cleaning its values."""
    resolved_path = resolve_india_fare_csv_path(source_path)
    if not resolved_path.is_file():
        raise FileNotFoundError(
            f"India fare CSV does not exist or is not a file: {resolved_path}"
        )

    try:
        source_bytes = resolved_path.read_bytes()
    except OSError as exc:
        raise IndiaFareIngestionError(
            f"Unable to read India fare CSV at {resolved_path}: {exc}"
        ) from exc

    try:
        frame = pd.read_csv(
            BytesIO(source_bytes),
            dtype={column: "string" for column in TEXT_COLUMNS},
            keep_default_na=False,
            na_values=[""],
        )
    except (pd.errors.EmptyDataError, pd.errors.ParserError, UnicodeDecodeError) as exc:
        raise IndiaFareIngestionError(
            f"Unable to parse India fare CSV at {resolved_path}: {exc}"
        ) from exc

    missing_counts = validate_india_fare_frame(frame)
    # Positional rows map to physical CSV lines in this verified snapshot:
    # it has no blank or multiline records.
    frame.index = pd.RangeIndex(
        start=2,
        stop=len(frame) + 2,
        name="source_row_number",
    )

    return IndiaFareIngestionResult(
        dataset_id=DATASET_ID,
        source_path=resolved_path,
        source_filename=resolved_path.name,
        sha256=hashlib.sha256(source_bytes).hexdigest(),
        missing_counts=missing_counts,
        data=frame,
    )
