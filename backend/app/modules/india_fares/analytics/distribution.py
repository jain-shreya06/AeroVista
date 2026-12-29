from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal
from math import fsum, isfinite
from numbers import Integral, Rational, Real


def _valid_price(value: object) -> int | None:
    if isinstance(value, bool):
        return None

    if isinstance(value, Integral):
        return int(value) if value >= 0 else None

    if isinstance(value, Rational):
        if value < 0 or value.denominator != 1:
            return None
        return int(value)

    if isinstance(value, Decimal):
        if (
            not value.is_finite()
            or value < 0
            or value != value.to_integral_value()
        ):
            return None
        return int(value)

    if isinstance(value, Real):
        try:
            if not isfinite(value) or value < 0 or value % 1 != 0:
                return None
            return int(value)
        except (OverflowError, TypeError, ValueError):
            return None

    return None


def _mean(prices: list[int]) -> float:
    try:
        return fsum(prices) / len(prices)
    except OverflowError:
        scale = max(prices)
        scaled_mean = fsum(price / scale for price in prices) / len(prices)
        return float(scale) * scaled_mean


def _percentile(prices: list[int], percentile: int) -> int | float:
    lower_index, remainder = divmod((len(prices) - 1) * percentile, 100)
    lower = prices[lower_index]
    if remainder == 0:
        return lower

    upper = prices[lower_index + 1]
    return lower + (upper - lower) * (remainder / 100)


def calculate_fare_distribution(
    prices: Iterable[object],
) -> dict[str, int | float | None]:
    """Calculate descriptive statistics for valid non-negative integer fares."""
    valid_prices = [
        price
        for value in prices
        if (price := _valid_price(value)) is not None
    ]
    valid_prices.sort()
    observation_count = len(valid_prices)

    if observation_count == 0:
        return {
            "observation_count": 0,
            "price_min": None,
            "price_max": None,
            "price_mean": None,
            "price_median": None,
            "price_p5": None,
            "price_p10": None,
            "price_p25": None,
            "price_p75": None,
            "price_p90": None,
            "price_p95": None,
            "price_iqr": None,
        }

    price_p25 = _percentile(valid_prices, 25)
    price_p75 = _percentile(valid_prices, 75)
    return {
        "observation_count": observation_count,
        "price_min": valid_prices[0],
        "price_max": valid_prices[-1],
        "price_mean": _mean(valid_prices),
        "price_median": _percentile(valid_prices, 50),
        "price_p5": _percentile(valid_prices, 5),
        "price_p10": _percentile(valid_prices, 10),
        "price_p25": price_p25,
        "price_p75": price_p75,
        "price_p90": _percentile(valid_prices, 90),
        "price_p95": _percentile(valid_prices, 95),
        "price_iqr": price_p75 - price_p25,
    }