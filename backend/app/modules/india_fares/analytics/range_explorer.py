from __future__ import annotations

from collections.abc import Iterable
from fractions import Fraction
from heapq import heappop, heappush
from math import ceil, cbrt, isfinite, log2
from numbers import Integral

from .distribution import _valid_price
from .variability import (
    _calculate_fare_variability_for_valid_prices,
    _exact_type_7_percentile,
)


class InvalidSelectedBinError(ValueError):
    """The selected histogram bin does not exist in the requested cohort."""


def _sturges_bin_count(observation_count: int) -> int:
    return min(50, max(1, ceil(log2(observation_count) + 1)))


def _freedman_diaconis_bin_count(
    prices: list[int],
) -> tuple[int, float] | None:
    observation_count = len(prices)
    sorted_prices = sorted(prices)
    interquartile_range = (
        _exact_type_7_percentile(sorted_prices, 75)
        - _exact_type_7_percentile(sorted_prices, 25)
    )
    if interquartile_range <= 0:
        return None

    try:
        estimated_width = (
            float(2 * interquartile_range) / cbrt(observation_count)
        )
    except (OverflowError, ValueError):
        return None
    if not isfinite(estimated_width) or estimated_width <= 0:
        return None

    price_range = max(prices) - min(prices)
    twice_iqr = 2 * interquartile_range
    numerator = (
        price_range**3
        * observation_count
        * twice_iqr.denominator**3
    )
    denominator = twice_iqr.numerator**3

    lower = 1
    upper = 50
    if upper**3 * denominator < numerator:
        return 50, estimated_width
    while lower < upper:
        midpoint = (lower + upper) // 2
        if midpoint**3 * denominator >= numerator:
            upper = midpoint
        else:
            lower = midpoint + 1
    return lower, estimated_width


def _display_number(value: Fraction) -> int | float | Fraction:
    if value.denominator == 1:
        return value.numerator
    try:
        displayed = float(value)
    except OverflowError:
        return value
    if isfinite(displayed):
        return displayed
    return value


def _display_boundaries(
    boundaries: list[Fraction],
    minimum: int,
    maximum: int,
) -> list[int | float | Fraction]:
    displayed = [_display_number(boundary) for boundary in boundaries]
    if (
        displayed[0] <= minimum
        and displayed[-1] >= maximum
        and all(left < right for left, right in zip(displayed, displayed[1:]))
    ):
        return displayed
    return [
        boundary.numerator
        if boundary.denominator == 1
        else boundary
        for boundary in boundaries
    ]


def _calculate_fare_range_explorer_for_valid_prices(
    cohort: list[int],
    *,
    scenario: str = "original",
    source_observation_count: int,
    excluded_outlier_count: int,
    outlier_analysis_available: bool,
    selected_bin_index: int | None = None,
    inspection_limit: int = 100,
) -> dict[str, object]:
    """Build a deterministic histogram for an already prepared cohort."""
    observation_count = len(cohort)

    if observation_count == 0:
        if selected_bin_index is not None:
            raise InvalidSelectedBinError(
                "selected_bin_index does not identify a bin"
            )
        return {
            "scenario": scenario,
            "source_observation_count": source_observation_count,
            "observation_count": 0,
            "excluded_outlier_count": excluded_outlier_count,
            "outlier_analysis_available": outlier_analysis_available,
            "binning": {
                "method": "empty",
                "bin_count": 0,
                "bin_width": None,
                "estimated_bin_width": None,
            },
            "bins": [],
            "inspection": None,
        }

    minimum = min(cohort)
    maximum = max(cohort)
    estimated_bin_width: float | None = None
    if minimum == maximum:
        method = "single_value"
        bin_count = 1
    else:
        fd_result = _freedman_diaconis_bin_count(cohort)
        if fd_result is None:
            method = "sturges"
            bin_count = _sturges_bin_count(observation_count)
        else:
            method = "freedman_diaconis"
            bin_count, estimated_bin_width = fd_result

    exact_boundaries = [
        Fraction(minimum)
        + Fraction((maximum - minimum) * index, bin_count)
        for index in range(bin_count + 1)
    ]
    boundaries = _display_boundaries(exact_boundaries, minimum, maximum)
    exact_bin_width = Fraction(maximum - minimum, bin_count)
    bin_width = (
        0.0 if method == "single_value" else _display_number(exact_bin_width)
    )

    counts = [0] * bin_count
    inspection_heap: list[int] = []
    for price in cohort:
        if minimum == maximum:
            bin_index = 0
        else:
            bin_index = ((price - minimum) * bin_count) // (maximum - minimum)
            if bin_index == bin_count:
                bin_index -= 1
        counts[bin_index] += 1
        if bin_index == selected_bin_index and inspection_limit:
            if len(inspection_heap) < inspection_limit:
                heappush(inspection_heap, -price)
            elif price < -inspection_heap[0]:
                heappop(inspection_heap)
                heappush(inspection_heap, -price)

    bins: list[dict[str, object]] = []
    cumulative_count = 0
    for index, count in enumerate(counts):
        cumulative_count += count
        bins.append(
            {
                "index": index,
                "lower_bound": boundaries[index],
                "upper_bound": boundaries[index + 1],
                "count": count,
                "percentage": 100.0 * count / observation_count,
                "cumulative_count": cumulative_count,
                "cumulative_percentage": (
                    100.0 * cumulative_count / observation_count
                ),
                "upper_inclusive": index == bin_count - 1,
            }
        )

    inspection = None
    if selected_bin_index is not None:
        if selected_bin_index >= bin_count:
            raise InvalidSelectedBinError(
                "selected_bin_index does not identify a bin"
            )
        observations = sorted(-price for price in inspection_heap)
        inspection = {
            "bin_index": selected_bin_index,
            "total_count": counts[selected_bin_index],
            "observations": observations,
            "truncated": counts[selected_bin_index] > inspection_limit,
        }

    return {
        "scenario": scenario,
        "source_observation_count": source_observation_count,
        "observation_count": observation_count,
        "excluded_outlier_count": excluded_outlier_count,
        "outlier_analysis_available": outlier_analysis_available,
        "binning": {
            "method": method,
            "bin_count": bin_count,
            "bin_width": bin_width,
            "estimated_bin_width": estimated_bin_width,
        },
        "bins": bins,
        "inspection": inspection,
    }


def calculate_fare_range_explorer(
    prices: Iterable[object],
    *,
    scenario: str = "original",
    selected_bin_index: int | None = None,
    inspection_limit: int = 100,
) -> dict[str, object]:
    """Build a deterministic histogram for valid integer fares."""
    if not isinstance(scenario, str):
        raise TypeError("scenario must be a string")
    if scenario not in ("original", "outlier_excluded"):
        raise ValueError("scenario must be 'original' or 'outlier_excluded'")

    if selected_bin_index is not None:
        if isinstance(selected_bin_index, bool) or not isinstance(
            selected_bin_index, Integral
        ):
            raise TypeError("selected_bin_index must be an integer or None")
        selected_bin_index = int(selected_bin_index)
        if selected_bin_index < 0:
            raise ValueError("selected_bin_index must be non-negative")

    if isinstance(inspection_limit, bool) or not isinstance(
        inspection_limit, Integral
    ):
        raise TypeError("inspection_limit must be an integer")
    inspection_limit = int(inspection_limit)
    if inspection_limit < 0:
        raise ValueError("inspection_limit must be non-negative")

    valid_prices = [
        price
        for value in prices
        if (price := _valid_price(value)) is not None
    ]
    try:
        variability, exact_tukey = _calculate_fare_variability_for_valid_prices(
            valid_prices
        )
    except (ArithmeticError, ValueError):
        variability = {"outlier_analysis_available": False}
        exact_tukey = {"available": False}

    analysis_available = (
        len(valid_prices) >= 20
        and variability.get("outlier_analysis_available") is True
        and exact_tukey.get("available") is True
    )
    outlier_excluded_prices = valid_prices
    if analysis_available:
        lower_fence = exact_tukey.get("lower_fence")
        upper_fence = exact_tukey.get("upper_fence")
        if (
            isinstance(lower_fence, Fraction)
            and isinstance(upper_fence, Fraction)
            and lower_fence <= upper_fence
        ):
            outlier_excluded_prices = [
                price
                for price in valid_prices
                if lower_fence <= price <= upper_fence
            ]
        else:
            analysis_available = False

    excluded_outlier_count = (
        len(valid_prices) - len(outlier_excluded_prices)
        if analysis_available
        else 0
    )
    cohort = (
        valid_prices if scenario == "original" else outlier_excluded_prices
    )
    return _calculate_fare_range_explorer_for_valid_prices(
        cohort,
        scenario=scenario,
        source_observation_count=len(valid_prices),
        excluded_outlier_count=excluded_outlier_count,
        outlier_analysis_available=analysis_available,
        selected_bin_index=selected_bin_index,
        inspection_limit=inspection_limit,
    )