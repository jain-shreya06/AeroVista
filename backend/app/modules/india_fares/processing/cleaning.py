from __future__ import annotations

import re
from datetime import datetime

import pandas as pd

from ..data.ingestion import EXPECTED_COLUMNS

_JOURNEY_DATE_FORMAT = "%d-%m-%Y"
_ARRIVAL_DATE_TIME_FORMAT = "%d-%m-%Y %H:%M"
_ARRIVAL_DATE_TIME_PATTERN = re.compile(
    r"[0-9]{2}-[0-9]{2}-[0-9]{4} [0-9]{2}:[0-9]{2}"
)
_CLOCK_PATTERN = re.compile(r"(?P<hour>[0-9]{2}):(?P<minute>[0-9]{2})")
_DURATION_PATTERN = re.compile(
    r"(?:(?P<hours>[0-9]+)h)?(?:\s*(?P<minutes>[0-9]+)m)?"
)
_MAX_INT64 = 2**63 - 1


def _parse_clock_minutes(value: object) -> int | None:
    if not isinstance(value, str):
        return None

    match = _CLOCK_PATTERN.fullmatch(value)
    if match is None:
        return None

    hour = int(match.group("hour"))
    minute = int(match.group("minute"))
    if hour > 23 or minute > 59:
        return None
    return hour * 60 + minute


def _parse_duration_minutes(value: object) -> int | None:
    if not isinstance(value, str):
        return None

    match = _DURATION_PATTERN.fullmatch(value)
    if match is None:
        return None

    hours_text = match.group("hours")
    minutes_text = match.group("minutes")
    if hours_text is None and minutes_text is None:
        return None

    try:
        hours = int(hours_text) if hours_text is not None else 0
        minutes = int(minutes_text) if minutes_text is not None else 0
    except ValueError:
        return None

    if minutes > 59:
        return None

    total_minutes = hours * 60 + minutes
    if total_minutes > _MAX_INT64:
        return None
    return total_minutes


def _has_embedded_arrival_date(value: object) -> bool:
    if not isinstance(value, str) or not _ARRIVAL_DATE_TIME_PATTERN.fullmatch(value):
        return False

    try:
        parsed = datetime.strptime(value, _ARRIVAL_DATE_TIME_FORMAT)
    except ValueError:
        return False
    return parsed.strftime(_ARRIVAL_DATE_TIME_FORMAT) == value


def clean_india_fare_data(source_frame: pd.DataFrame) -> pd.DataFrame:
    """Return a copied India fare frame with parsed fields and quality flags.

    Original values, records, order, and index are preserved. Tukey fare bounds
    use all non-missing source fares in this frame, including duplicate rows,
    with pandas' linear quartile interpolation; the flag does not mark invalid
    records or remove observations.
    """
    if not isinstance(source_frame, pd.DataFrame):
        raise TypeError("source_frame must be a pandas DataFrame.")
    if tuple(source_frame.columns) != EXPECTED_COLUMNS:
        raise ValueError(
            "source_frame must contain the validated India fare columns "
            f"in the expected order: {EXPECTED_COLUMNS}."
        )

    processed = source_frame.copy(deep=True)

    journey_source = source_frame["Date_of_Journey"]
    journey_parsed = pd.to_datetime(
        journey_source,
        format=_JOURNEY_DATE_FORMAT,
        errors="coerce",
    )
    journey_parse_failed = [
        not pd.isna(source_value)
        and (
            pd.isna(parsed_value)
            or parsed_value.strftime(_JOURNEY_DATE_FORMAT) != source_value
        )
        for source_value, parsed_value in zip(
            journey_source.array, journey_parsed.array
        )
    ]
    processed["journey_date_parsed"] = journey_parsed
    processed["journey_date_parse_failed"] = pd.Series(
        journey_parse_failed,
        index=source_frame.index,
        dtype=bool,
    )

    departure_source = source_frame["Dep_Time"]
    departure_minutes = [
        _parse_clock_minutes(value) for value in departure_source.array
    ]
    processed["departure_minutes_after_midnight"] = pd.array(
        departure_minutes,
        dtype="Int64",
    )
    processed["departure_time_parse_failed"] = pd.Series(
        [
            not pd.isna(source_value) and parsed_value is None
            for source_value, parsed_value in zip(
                departure_source.array, departure_minutes
            )
        ],
        index=source_frame.index,
        dtype=bool,
    )

    arrival_source = source_frame["Arrival_Time"]
    processed["arrival_contains_embedded_date"] = pd.Series(
        [_has_embedded_arrival_date(value) for value in arrival_source.array],
        index=source_frame.index,
        dtype=bool,
    )

    duration_source = source_frame["Duration"]
    duration_minutes = [
        _parse_duration_minutes(value) for value in duration_source.array
    ]
    processed["duration_minutes"] = pd.array(
        duration_minutes,
        dtype="Int64",
    )
    processed["duration_parse_failed"] = pd.Series(
        [
            not pd.isna(source_value) and parsed_value is None
            for source_value, parsed_value in zip(
                duration_source.array, duration_minutes
            )
        ],
        index=source_frame.index,
        dtype=bool,
    )
    processed["duration_over_24_hours"] = (
        processed["duration_minutes"].gt(24 * 60).fillna(False).astype(bool)
    )

    processed["route_or_stops_missing"] = (
        source_frame["Route"].isna() | source_frame["Total_Stops"].isna()
    )
    processed["is_exact_duplicate_group_member"] = source_frame.duplicated(
        subset=list(EXPECTED_COLUMNS),
        keep=False,
    )

    price = source_frame["Price"]
    first_quartile, third_quartile = price.quantile(
        [0.25, 0.75],
        interpolation="linear",
    )
    interquartile_range = third_quartile - first_quartile
    lower_fence = first_quartile - 1.5 * interquartile_range
    upper_fence = third_quartile + 1.5 * interquartile_range
    processed["price_tukey_iqr_outlier"] = (
        (price < lower_fence) | (price > upper_fence)
    ).fillna(False).astype(bool)

    return processed
