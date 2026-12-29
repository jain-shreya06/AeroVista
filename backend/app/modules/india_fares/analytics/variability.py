from __future__ import annotations

from collections.abc import Iterable
from math import sqrt

from .distribution import _valid_price, calculate_fare_distribution


def calculate_fare_variability(
    prices: Iterable[object],
) -> dict[str, int | float | bool | None]:
    """Calculate population variability and Tukey outliers for valid fares."""
    valid_prices = [
        price
        for value in prices
        if (price := _valid_price(value)) is not None
    ]
    distribution = calculate_fare_distribution(valid_prices)
    observation_count = distribution["observation_count"]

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
        price_q1 = distribution["price_p25"]
        price_q3 = distribution["price_p75"]
        price_iqr = distribution["price_iqr"]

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

    outlier_analysis_available = observation_count >= 20
    if outlier_analysis_available:
        outlier_lower_fence = price_q1 - 1.5 * price_iqr
        outlier_upper_fence = price_q3 + 1.5 * price_iqr
        low_outlier_count = sum(
            price < outlier_lower_fence for price in valid_prices
        )
        high_outlier_count = sum(
            price > outlier_upper_fence for price in valid_prices
        )
        total_outlier_count = low_outlier_count + high_outlier_count
        low_outlier_percentage = 100 * low_outlier_count / observation_count
        high_outlier_percentage = 100 * high_outlier_count / observation_count
        total_outlier_percentage = 100 * total_outlier_count / observation_count
    else:
        outlier_lower_fence = None
        outlier_upper_fence = None
        low_outlier_count = None
        high_outlier_count = None
        total_outlier_count = None
        low_outlier_percentage = None
        high_outlier_percentage = None
        total_outlier_percentage = None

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
        "outlier_analysis_available": outlier_analysis_available,
        "outlier_lower_fence": outlier_lower_fence,
        "outlier_upper_fence": outlier_upper_fence,
        "low_outlier_count": low_outlier_count,
        "high_outlier_count": high_outlier_count,
        "total_outlier_count": total_outlier_count,
        "low_outlier_percentage": low_outlier_percentage,
        "high_outlier_percentage": high_outlier_percentage,
        "total_outlier_percentage": total_outlier_percentage,
    }