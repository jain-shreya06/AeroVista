from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from numbers import Integral


@dataclass
class _AirlinePriceSummary:
    observation_count: int = 0
    price_min: int | None = None
    price_max: int | None = None
    price_total: int = 0

    def add(self, price: object) -> None:
        if isinstance(price, bool) or not isinstance(price, Integral) or price < 0:
            return

        value = int(price)
        self.observation_count += 1
        self.price_min = value if self.price_min is None else min(self.price_min, value)
        self.price_max = value if self.price_max is None else max(self.price_max, value)
        self.price_total += value

    def as_result(self, airline: str) -> dict[str, object]:
        return {
            "airline": airline,
            "observation_count": self.observation_count,
            "price_min": self.price_min,
            "price_max": self.price_max,
            "price_mean": round(self.price_total / self.observation_count, 2)
            if self.observation_count
            else None,
        }


def group_airline_prices(
    airline_prices: Iterable[tuple[object, object]],
) -> tuple[dict[str, object], ...]:
    """Group valid integer fare observations by their exact airline label."""
    summaries: dict[str, _AirlinePriceSummary] = {}
    for airline, price in airline_prices:
        if not isinstance(airline, str):
            continue
        summary = summaries.setdefault(airline, _AirlinePriceSummary())
        summary.add(price)

    return tuple(
        summary.as_result(airline)
        for airline, summary in summaries.items()
    )