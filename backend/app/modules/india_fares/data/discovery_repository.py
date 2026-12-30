from __future__ import annotations

import json
import logging
import re
import threading
from collections.abc import Iterator
from datetime import date, datetime
from numbers import Integral
from pathlib import Path
from typing import Any, ClassVar

from app.modules.india_fares.comparison.calculator import group_airline_prices
from app.shared.errors import IndiaFareDatasetUnavailableError

logger = logging.getLogger(__name__)

_PROJECT_ROOT_MARKER = Path("backend") / "pyproject.toml"
_PROCESSED_RELATIVE_PATH = (
    Path("data") / "processed" / "india_fares" / "india_fares_processed.parquet"
)
_METADATA_RELATIVE_PATH = (
    Path("data") / "metadata" / "india_fares" / "india_fares_metadata.json"
)
_EXPECTED_RECORD_COUNT = 10_683
_ORIGINAL_COLUMNS = (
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
_DERIVED_COLUMNS = (
    "journey_date_parsed",
    "journey_date_parse_failed",
    "departure_minutes_after_midnight",
    "departure_time_parse_failed",
    "arrival_contains_embedded_date",
    "duration_minutes",
    "duration_parse_failed",
    "duration_over_24_hours",
    "route_or_stops_missing",
    "is_exact_duplicate_group_member",
    "price_tukey_iqr_outlier",
)
_PUBLIC_COLUMNS = _ORIGINAL_COLUMNS + _DERIVED_COLUMNS
_PROCESSED_COLUMNS = ("source_row_number",) + _PUBLIC_COLUMNS
_STOP_COUNT_LABELS = {
    0: "non-stop",
    1: "1 stop",
    2: "2 stops",
    3: "3 stops",
    4: "4 stops",
}
_STOP_LABEL_COUNTS = {label: count for count, label in _STOP_COUNT_LABELS.items()}
_SORT_COLUMN_NAMES = {
    "price": "Price",
    "journey_date_parsed": "journey_date_parsed",
    "duration_minutes": "duration_minutes",
    "departure_minutes_after_midnight": "departure_minutes_after_midnight",
    "total_stops": "Total_Stops",
    "airline": "Airline",
    "source": "Source",
    "destination": "Destination",
}
_DERIVED_DTYPES = {
    "journey_date_parsed": "datetime64[us]",
    "journey_date_parse_failed": "bool",
    "departure_minutes_after_midnight": "Int64",
    "departure_time_parse_failed": "bool",
    "arrival_contains_embedded_date": "bool",
    "duration_minutes": "Int64",
    "duration_parse_failed": "bool",
    "duration_over_24_hours": "bool",
    "route_or_stops_missing": "bool",
    "is_exact_duplicate_group_member": "bool",
    "price_tukey_iqr_outlier": "bool",
}
_QUALITY_FLAG_COLUMNS = (
    "journey_date_parse_failed",
    "departure_time_parse_failed",
    "arrival_contains_embedded_date",
    "duration_parse_failed",
    "duration_over_24_hours",
    "route_or_stops_missing",
    "is_exact_duplicate_group_member",
    "price_tukey_iqr_outlier",
)
_EXPECTED_SOURCE_MISSING_COUNTS = {
    column: int(column in {"Route", "Total_Stops"})
    for column in _ORIGINAL_COLUMNS
}
_EXPECTED_SHA256 = re.compile(r"[0-9a-f]{64}")


def _normalize_journey_date_sort_key(
    value: object,
    pandas_nat: object,
) -> date | None:
    if value is None or value is pandas_nat:
        return None
    if not isinstance(value, (date, datetime)):
        return None
    try:
        return date(value.year, value.month, value.day)
    except (AttributeError, OverflowError, TypeError, ValueError):
        return None


def _find_project_root() -> Path:
    module_path = Path(__file__).resolve()
    for ancestor in module_path.parents:
        if (ancestor / _PROJECT_ROOT_MARKER).is_file():
            return ancestor
    raise FileNotFoundError("Could not locate the AeroVista project root.")


def _reject_duplicate_json_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Metadata contains a duplicate JSON key.")
        result[key] = value
    return result


def _required_int(metadata: dict[str, object], key: str) -> int:
    value = metadata.get(key)
    if type(value) is not int:
        raise ValueError(f"Metadata field {key!r} must be an integer.")
    return value


class IndiaFareDiscoveryRepository:
    """Read and validate the immutable processed India fare observation set."""

    _cache: ClassVar[
        dict[tuple[Path, Path], tuple[tuple[object, ...], ...]]
    ] = {}
    _cache_lock: ClassVar[threading.Lock] = threading.Lock()

    def __init__(
        self,
        parquet_path: Path | None = None,
        metadata_path: Path | None = None,
    ) -> None:
        project_root = (
            _find_project_root()
            if parquet_path is None or metadata_path is None
            else None
        )
        self._parquet_path = (
            (project_root / _PROCESSED_RELATIVE_PATH).resolve()
            if parquet_path is None
            else parquet_path.expanduser().resolve()
        )
        self._metadata_path = (
            (project_root / _METADATA_RELATIVE_PATH).resolve()
            if metadata_path is None
            else metadata_path.expanduser().resolve()
        )

    def compare_fares(
        self,
        *,
        source: str,
        destination: str,
        journey_date: date,
        total_stops: int,
    ) -> tuple[dict[str, object], ...]:
        """Aggregate exact-cohort fare observations by original airline label."""
        records = self._get_records()
        airline_index = _PUBLIC_COLUMNS.index("Airline")
        source_index = _PUBLIC_COLUMNS.index("Source")
        destination_index = _PUBLIC_COLUMNS.index("Destination")
        total_stops_index = _PUBLIC_COLUMNS.index("Total_Stops")
        journey_date_index = _PUBLIC_COLUMNS.index("journey_date_parsed")
        price_index = _PUBLIC_COLUMNS.index("Price")
        stop_label = _STOP_COUNT_LABELS.get(total_stops)
        if stop_label is None:
            return ()

        def matching_airline_prices() -> Iterator[tuple[object, object]]:
            for row in records:
                if row[source_index] != source:
                    continue
                if row[destination_index] != destination:
                    continue
                if row[total_stops_index] != stop_label:
                    continue
                if (
                    _normalize_journey_date_sort_key(
                        row[journey_date_index],
                        pandas_nat=None,
                    )
                    != journey_date
                ):
                    continue
                yield row[airline_index], row[price_index]

        return group_airline_prices(matching_airline_prices())

    def _iter_matching_rows(
        self,
        records: tuple[tuple[object, ...], ...],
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
    ) -> Iterator[tuple[object, ...]]:
        airline_index = _PUBLIC_COLUMNS.index("Airline")
        source_index = _PUBLIC_COLUMNS.index("Source")
        destination_index = _PUBLIC_COLUMNS.index("Destination")
        total_stops_index = _PUBLIC_COLUMNS.index("Total_Stops")
        journey_date_index = _PUBLIC_COLUMNS.index("journey_date_parsed")
        price_index = _PUBLIC_COLUMNS.index("Price")
        duration_index = _PUBLIC_COLUMNS.index("duration_minutes")
        stop_label = (
            _STOP_COUNT_LABELS.get(total_stops)
            if total_stops is not None
            else None
        )

        for row in records:
            if airline is not None and row[airline_index] != airline:
                continue
            if source is not None and row[source_index] != source:
                continue
            if destination is not None and row[destination_index] != destination:
                continue
            if total_stops is not None and (
                stop_label is None or row[total_stops_index] != stop_label
            ):
                continue

            journey_date = row[journey_date_index]
            if journey_date_from is not None and (
                journey_date is None or journey_date < journey_date_from
            ):
                continue
            if journey_date_to is not None and (
                journey_date is None or journey_date > journey_date_to
            ):
                continue

            price = row[price_index]
            if price_min is not None or price_max is not None:
                if isinstance(price, bool) or not isinstance(price, Integral):
                    continue
                if price_min is not None and price < price_min:
                    continue
                if price_max is not None and price > price_max:
                    continue

            duration = row[duration_index]
            if duration_min is not None or duration_max is not None:
                if isinstance(duration, bool) or not isinstance(duration, Integral):
                    continue
                if duration_min is not None and duration < duration_min:
                    continue
                if duration_max is not None and duration > duration_max:
                    continue

            yield row

    def read_page(
        self,
        *,
        offset: int,
        limit: int,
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
    ) -> tuple[
        tuple[dict[str, object], ...],
        int,
        dict[str, int | float | None],
    ]:
        """Return a page, total count, and summary for matching observations."""
        if type(offset) is not int or offset < 0:
            raise ValueError("offset must be a non-negative integer.")
        if type(limit) is not int or limit < 0:
            raise ValueError("limit must be a non-negative integer.")
        if sort_order is not None and sort_by is None:
            raise ValueError("sort_order requires sort_by.")
        if sort_by is not None and sort_by not in _SORT_COLUMN_NAMES:
            raise ValueError("sort_by is not a supported field.")
        if sort_order not in {None, "asc", "desc"}:
            raise ValueError("sort_order must be 'asc' or 'desc'.")

        records = self._get_records()
        price_index = _PUBLIC_COLUMNS.index("Price")
        duration_index = _PUBLIC_COLUMNS.index("duration_minutes")
        sort_index = (
            _PUBLIC_COLUMNS.index(_SORT_COLUMN_NAMES[sort_by])
            if sort_by is not None
            else None
        )
        descending = sort_order == "desc"
        page_end = offset + limit
        page_rows = []
        matching_rows = [] if sort_by is not None else None
        total_records = 0
        price_minimum = None
        price_maximum = None
        price_total = 0
        price_count = 0
        duration_minimum = None
        duration_maximum = None
        duration_total = 0
        duration_count = 0
        matching_row_iterator = self._iter_matching_rows(
            records,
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
        for row in matching_row_iterator:
            price = row[price_index]
            duration = row[duration_index]
            if not isinstance(price, bool) and isinstance(price, Integral):
                price_value = int(price)
                price_minimum = (
                    price_value
                    if price_minimum is None
                    else min(price_minimum, price_value)
                )
                price_maximum = (
                    price_value
                    if price_maximum is None
                    else max(price_maximum, price_value)
                )
                price_total += price_value
                price_count += 1

            if not isinstance(duration, bool) and isinstance(duration, Integral):
                duration_value = int(duration)
                duration_minimum = (
                    duration_value
                    if duration_minimum is None
                    else min(duration_minimum, duration_value)
                )
                duration_maximum = (
                    duration_value
                    if duration_maximum is None
                    else max(duration_maximum, duration_value)
                )
                duration_total += duration_value
                duration_count += 1

            if matching_rows is not None:
                matching_rows.append(row)
            elif offset <= total_records < page_end:
                page_rows.append(row)
            total_records += 1

        summary = {
            "price_min": price_minimum,
            "price_max": price_maximum,
            "price_mean": round(price_total / price_count, 2)
            if price_count
            else None,
            "duration_min_minutes": duration_minimum,
            "duration_max_minutes": duration_maximum,
            "duration_mean_minutes": round(duration_total / duration_count, 2)
            if duration_count
            else None,
        }

        if matching_rows is not None and sort_index is not None:
            valid_rows = []
            invalid_rows = []
            pandas_nat = None
            if sort_by == "journey_date_parsed":
                import pandas as pd

                pandas_nat = pd.NaT
            for row in matching_rows:
                value = row[sort_index]
                if sort_by == "total_stops":
                    value = (
                        _STOP_LABEL_COUNTS.get(value)
                        if isinstance(value, str)
                        else None
                    )
                elif sort_by in {
                    "price",
                    "duration_minutes",
                    "departure_minutes_after_midnight",
                }:
                    if isinstance(value, bool) or not isinstance(value, Integral):
                        value = None
                elif sort_by == "journey_date_parsed":
                    value = _normalize_journey_date_sort_key(value, pandas_nat)
                elif not isinstance(value, str):
                    value = None

                if value is None:
                    invalid_rows.append(row)
                else:
                    valid_rows.append((value, row))

            valid_rows.sort(key=lambda item: item[0], reverse=descending)
            valid_end = min(page_end, len(valid_rows))
            page_rows = [row for _, row in valid_rows[offset:valid_end]]
            invalid_offset = max(offset - len(valid_rows), 0)
            remaining_limit = limit - len(page_rows)
            if remaining_limit:
                page_rows.extend(
                    invalid_rows[invalid_offset : invalid_offset + remaining_limit]
                )

        page = tuple(
            {column: value for column, value in zip(_PUBLIC_COLUMNS, row)}
            for row in page_rows
        )
        return page, total_records, summary

    def read_filtered_cohort(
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
    ) -> tuple[dict[str, object], ...]:
        matching_rows = self._iter_matching_rows(
            self._get_records(),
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
        return tuple(
            {column: value for column, value in zip(_PUBLIC_COLUMNS, row)}
            for row in matching_rows
        )

    def _get_records(self) -> tuple[tuple[object, ...], ...]:
        cache_key = (self._parquet_path, self._metadata_path)
        with self._cache_lock:
            cached = self._cache.get(cache_key)
            if cached is not None:
                return cached

            try:
                records = self._load_validated_records()
            except Exception as error:
                logger.exception("India fare discovery dataset could not be loaded.")
                raise IndiaFareDatasetUnavailableError() from error

            self._cache[cache_key] = records
            return records

    def _load_validated_records(self) -> tuple[tuple[object, ...], ...]:
        try:
            import pandas as pd
        except ImportError as error:
            raise RuntimeError(
                "Pandas and PyArrow are required for fare discovery."
            ) from error

        metadata = self._load_and_validate_metadata()
        if not self._parquet_path.is_file():
            raise FileNotFoundError("Processed India fare artifact is missing.")

        frame = pd.read_parquet(self._parquet_path, engine="pyarrow")
        self._validate_frame(frame, metadata, pd)

        public_indexes = tuple(frame.columns.get_loc(column) for column in _PUBLIC_COLUMNS)
        records = []
        for values in frame.itertuples(index=False, name=None):
            records.append(
                tuple(self._python_value(values[index], pd) for index in public_indexes)
            )
        return tuple(records)

    def _load_and_validate_metadata(self) -> dict[str, object]:
        with self._metadata_path.open(encoding="utf-8") as metadata_file:
            metadata = json.load(
                metadata_file,
                object_pairs_hook=_reject_duplicate_json_keys,
            )
        if not isinstance(metadata, dict):
            raise ValueError("Metadata must be a JSON object.")

        if metadata.get("dataset_id") != "india_fares":
            raise ValueError("Metadata dataset identifier is invalid.")
        if _required_int(metadata, "source_record_count") != _EXPECTED_RECORD_COUNT:
            raise ValueError("Metadata source record count is unexpected.")
        if _required_int(metadata, "processed_record_count") != _EXPECTED_RECORD_COUNT:
            raise ValueError("Metadata processed record count is unexpected.")
        if _required_int(metadata, "source_column_count") != len(_ORIGINAL_COLUMNS):
            raise ValueError("Metadata source column count is unexpected.")
        if _required_int(metadata, "processed_column_count") != len(_PROCESSED_COLUMNS):
            raise ValueError("Metadata processed column count is unexpected.")
        if metadata.get("output_filename") != self._parquet_path.name:
            raise ValueError("Metadata does not identify the processed artifact.")
        source_hash = metadata.get("source_sha256")
        if (
            not isinstance(source_hash, str)
            or _EXPECTED_SHA256.fullmatch(source_hash) is None
        ):
            raise ValueError("Metadata source hash is invalid.")

        groups = metadata.get("processed_column_groups")
        if not isinstance(groups, dict) or (
            groups.get("original_source_columns") != list(_ORIGINAL_COLUMNS)
            or groups.get("derived_columns") != list(_DERIVED_COLUMNS)
            or groups.get("lineage_columns") != ["source_row_number"]
        ):
            raise ValueError("Metadata processed column groups are invalid.")
        if metadata.get("derived_fields") != _DERIVED_DTYPES:
            raise ValueError("Metadata derived field types are invalid.")

        missing_counts = metadata.get("original_missing_value_counts")
        if (
            not isinstance(missing_counts, dict)
            or set(missing_counts) != set(_ORIGINAL_COLUMNS)
            or any(type(count) is not int or count < 0 for count in missing_counts.values())
            or missing_counts != _EXPECTED_SOURCE_MISSING_COUNTS
        ):
            raise ValueError("Metadata source missing-value counts are invalid.")
        quality_counts = metadata.get("quality_flag_counts")
        if not isinstance(quality_counts, dict) or set(quality_counts) != set(
            _QUALITY_FLAG_COLUMNS
        ):
            raise ValueError("Metadata quality flag counts are invalid.")
        for count in quality_counts.values():
            if type(count) is not int or count < 0:
                raise ValueError("Metadata quality flag count is invalid.")

        minimum = _required_int(metadata, "source_row_number_min")
        maximum = _required_int(metadata, "source_row_number_max")
        if (
            minimum != 2
            or maximum != _EXPECTED_RECORD_COUNT + 1
            or maximum - minimum + 1 != _EXPECTED_RECORD_COUNT
        ):
            raise ValueError("Metadata source row bounds are invalid.")
        return metadata

    @staticmethod
    def _validate_frame(
        frame: Any,
        metadata: dict[str, object],
        pd: Any,
    ) -> None:
        if tuple(frame.columns) != _PROCESSED_COLUMNS:
            raise ValueError("Processed artifact columns do not match the required schema.")
        if len(frame) != _EXPECTED_RECORD_COUNT:
            raise ValueError("Processed artifact record count is unexpected.")

        lineage = frame["source_row_number"]
        if not pd.api.types.is_integer_dtype(lineage.dtype) or pd.api.types.is_bool_dtype(
            lineage.dtype
        ):
            raise ValueError("Source lineage column must contain integers.")
        if (
            lineage.isna().any()
            or lineage.duplicated().any()
            or not lineage.is_monotonic_increasing
        ):
            raise ValueError("Source lineage values are missing, repeated, or unordered.")
        if (
            int(lineage.iloc[0]) != metadata["source_row_number_min"]
            or int(lineage.iloc[-1]) != metadata["source_row_number_max"]
        ):
            raise ValueError("Source lineage bounds do not match metadata.")

        for column in _ORIGINAL_COLUMNS[:-1]:
            series = frame[column]
            if not pd.api.types.is_string_dtype(series.dtype):
                raise ValueError(f"Source column {column!r} is not string-compatible.")
            if any(
                not pd.isna(value) and not isinstance(value, str)
                for value in series.array
            ):
                raise ValueError(f"Source column {column!r} contains non-string values.")
            if column not in {"Route", "Total_Stops"} and series.isna().any():
                raise ValueError(f"Required source column {column!r} contains null values.")

        fares = frame["Price"]
        if (
            not pd.api.types.is_integer_dtype(fares.dtype)
            or pd.api.types.is_bool_dtype(fares.dtype)
            or fares.isna().any()
            or any(
                isinstance(value, bool)
                or not isinstance(value, Integral)
                or value < 0
                for value in fares.array
            )
        ):
            raise ValueError("Fare values must be non-negative integers.")

        journey_dates = frame["journey_date_parsed"]
        if not pd.api.types.is_datetime64_dtype(journey_dates.dtype):
            raise ValueError("Parsed journey dates must be datetime-compatible.")
        parse_failure_columns = {
            "journey_date_parse_failed": "journey_date_parsed",
            "departure_time_parse_failed": "departure_minutes_after_midnight",
            "duration_parse_failed": "duration_minutes",
        }
        for flag, parsed_value in parse_failure_columns.items():
            if not frame[parsed_value].isna().equals(frame[flag]):
                raise ValueError(f"Parse-failure flag {flag!r} does not match parsed values.")

        for column in ("departure_minutes_after_midnight", "duration_minutes"):
            series = frame[column]
            if not pd.api.types.is_integer_dtype(series.dtype) or pd.api.types.is_bool_dtype(
                series.dtype
            ):
                raise ValueError(f"Derived field {column!r} must be integer-compatible.")
            if any(
                not pd.isna(value)
                and (isinstance(value, bool) or not isinstance(value, Integral))
                for value in series.array
            ):
                raise ValueError(f"Derived field {column!r} contains non-integer values.")

        for column in _QUALITY_FLAG_COLUMNS:
            if (
                not pd.api.types.is_bool_dtype(frame[column].dtype)
                or frame[column].isna().any()
            ):
                raise ValueError(f"Quality flag {column!r} must contain non-null booleans.")

        actual_missing_counts = {
            column: int(frame[column].isna().sum()) for column in _ORIGINAL_COLUMNS
        }
        if actual_missing_counts != _EXPECTED_SOURCE_MISSING_COUNTS:
            raise ValueError("Source missing-value profile does not match the dataset contract.")
        actual_quality_counts = {
            column: int(frame[column].sum()) for column in _QUALITY_FLAG_COLUMNS
        }
        if actual_quality_counts != metadata["quality_flag_counts"]:
            raise ValueError("Quality flag counts do not match metadata.")

        missing_route_or_stops = frame["Route"].isna() | frame["Total_Stops"].isna()
        if not missing_route_or_stops.equals(frame["route_or_stops_missing"]):
            raise ValueError("Missing-route quality flags do not match source values.")
        duplicate_members = frame[list(_ORIGINAL_COLUMNS)].duplicated(keep=False)
        if not duplicate_members.equals(frame["is_exact_duplicate_group_member"]):
            raise ValueError("Duplicate quality flags do not match source observations.")

        duration_over_24_hours = (
            frame["duration_minutes"].gt(24 * 60).fillna(False).astype(bool)
        )
        if not duration_over_24_hours.equals(frame["duration_over_24_hours"]):
            raise ValueError("Duration-over-24-hours flags do not match duration values.")

        first_quartile, third_quartile = fares.quantile(
            [0.25, 0.75],
            interpolation="linear",
        )
        interquartile_range = third_quartile - first_quartile
        expected_outliers = (
            (fares < first_quartile - 1.5 * interquartile_range)
            | (fares > third_quartile + 1.5 * interquartile_range)
        ).fillna(False).astype(bool)
        if not expected_outliers.equals(frame["price_tukey_iqr_outlier"]):
            raise ValueError("Fare outlier flags do not match fare values.")

    @staticmethod
    def _python_value(value: object, pd: Any) -> object:
        if pd.isna(value):
            return None
        if isinstance(value, pd.Timestamp):
            return value.date()
        if hasattr(value, "item"):
            return value.item()
        return value