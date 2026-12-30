from __future__ import annotations

from collections.abc import Iterable
from fractions import Fraction
from math import isfinite, sqrt

from .distribution import _valid_price, calculate_fare_distribution


def _exact_type_7_percentile(
    sorted_prices: list[int], percentile: int
) -> Fraction:
    lower_index, remainder = divmod(
        (len(sorted_prices) - 1) * percentile, 100
    )
    lower = sorted_prices[lower_index]
    if remainder == 0:
        return Fraction(lower)
    upper = sorted_prices[lower_index + 1]
    return Fraction(lower * 100 + (upper - lower) * remainder, 100)


def _display_fraction(value: Fraction) -> int | float | None:
    if value.denominator == 1:
        return value.numerator
    try:
        displayed = float(value)
    except (OverflowError, TypeError, ValueError):
        return None
    return displayed if isfinite(displayed) else None


def _calculate_exact_tukey_analysis(
    valid_prices: list[int],
) -> dict[str, object]:
    observation_count = len(valid_prices)
    if observation_count < 20:
        return {
            "available": False,
            "unavailability_reason": (
                "no_valid_observations"
                if observation_count == 0
                else "insufficient_sample_size"
            ),
            "q1": None,
            "q3": None,
            "iqr": None,
            "lower_fence": None,
            "upper_fence": None,
            "low_count": None,
            "high_count": None,
            "total_count": None,
        }

    sorted_prices = sorted(valid_prices)
    q1 = _exact_type_7_percentile(sorted_prices, 25)
    q3 = _exact_type_7_percentile(sorted_prices, 75)
    iqr = q3 - q1
    lower_fence = q1 - Fraction(3, 2) * iqr
    upper_fence = q3 + Fraction(3, 2) * iqr
    low_count = sum(price < lower_fence for price in valid_prices)
    high_count = sum(price > upper_fence for price in valid_prices)
    return {
        "available": True,
        "unavailability_reason": None,
        "q1": q1,
        "q3": q3,
        "iqr": iqr,
        "lower_fence": lower_fence,
        "upper_fence": upper_fence,
        "low_count": low_count,
        "high_count": high_count,
        "total_count": low_count + high_count,
    }


def _calculate_descriptive_variability_for_valid_prices(
    valid_prices: list[int],
    *,
    exact_tukey: dict[str, object] | None = None,
) -> dict[str, int | float | bool | None]:
    distribution = calculate_fare_distribution(valid_prices)
    observation_count = len(valid_prices)

    if observation_count == 0:
        price_mean = None
        price_median = None
        price_variance = None
        price_standard_deviation = None
        price_coefficient_of_variation = None
        price_mean_minus_median = None
        price_q1 = None
        price_q3 = None
        price_iqr = None
    else:
        price_mean = distribution["price_mean"]
        price_median = distribution["price_median"]
        sorted_prices = sorted(valid_prices)
        q1 = (
            exact_tukey.get("q1")
            if exact_tukey is not None
            else None
        )
        q3 = (
            exact_tukey.get("q3")
            if exact_tukey is not None
            else None
        )
        if not isinstance(q1, Fraction) or not isinstance(q3, Fraction):
            q1 = _exact_type_7_percentile(sorted_prices, 25)
            q3 = _exact_type_7_percentile(sorted_prices, 75)
        price_q1 = _display_fraction(q1)
        price_q3 = _display_fraction(q3)
        price_iqr = _display_fraction(q3 - q1)

        total = sum(valid_prices)
        sum_of_squares = sum(price * price for price in valid_prices)
        variance_numerator = (
            observation_count * sum_of_squares - total * total
        )
        price_variance = variance_numerator / observation_count**2
        price_standard_deviation = sqrt(price_variance)
        price_coefficient_of_variation = (
            price_standard_deviation / price_mean if price_mean > 0 else None
        )
        price_mean_minus_median = price_mean - price_median

    return {
        "observation_count": observation_count,
        "price_mean": price_mean,
        "price_median": price_median,
        "price_variance": price_variance,
        "price_standard_deviation": price_standard_deviation,
        "price_coefficient_of_variation": price_coefficient_of_variation,
        "price_mean_minus_median": price_mean_minus_median,
        "price_q1": price_q1,
        "price_q3": price_q3,
        "price_iqr": price_iqr,
    }


def _calculate_fare_variability_for_valid_prices(
    valid_prices: list[int],
) -> tuple[dict[str, int | float | bool | None], dict[str, object]]:
    exact_tukey = _calculate_exact_tukey_analysis(valid_prices)
    descriptive = _calculate_descriptive_variability_for_valid_prices(
        valid_prices,
        exact_tukey=exact_tukey,
    )
    observation_count = len(valid_prices)

    available = exact_tukey["available"] is True
    lower_fence = (
        _display_fraction(exact_tukey["lower_fence"])
        if available
        else None
    )
    upper_fence = (
        _display_fraction(exact_tukey["upper_fence"])
        if available
        else None
    )
    if available and (lower_fence is None or upper_fence is None):
        available = False

    if available:
        low_count = exact_tukey["low_count"]
        high_count = exact_tukey["high_count"]
        total_count = exact_tukey["total_count"]
        low_percentage = 100.0 * low_count / observation_count
        high_percentage = 100.0 * high_count / observation_count
        total_percentage = 100.0 * total_count / observation_count
    else:
        lower_fence = None
        upper_fence = None
        low_count = None
        high_count = None
        total_count = None
        low_percentage = None
        high_percentage = None
        total_percentage = None

    result: dict[str, int | float | bool | None] = {
        **descriptive,
        "outlier_analysis_available": available,
        "outlier_lower_fence": lower_fence,
        "outlier_upper_fence": upper_fence,
        "low_outlier_count": low_count,
        "high_outlier_count": high_count,
        "total_outlier_count": total_count,
        "low_outlier_percentage": low_percentage,
        "high_outlier_percentage": high_percentage,
        "total_outlier_percentage": total_percentage,
    }
    return result, exact_tukey


def calculate_fare_variability(
    prices: Iterable[object],
) -> dict[str, int | float | bool | None]:
    """Calculate population variability and Tukey outliers for valid fares."""
    valid_prices = [
        price
        for value in prices
        if (price := _valid_price(value)) is not None
    ]
    result, _ = _calculate_fare_variability_for_valid_prices(valid_prices)
    return result