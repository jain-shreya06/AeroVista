from __future__ import annotations

from collections.abc import Iterable
from fractions import Fraction
from math import isfinite
from numbers import Integral

from .distribution import _valid_price, calculate_fare_distribution
from .intelligence import (
    _calculate_fare_intelligence_for_valid_prices,
    _classify_evidence_quality,
)
from .range_explorer import _calculate_fare_range_explorer_for_valid_prices
from .variability import (
    _calculate_descriptive_variability_for_valid_prices,
    _calculate_fare_variability_for_valid_prices,
)


class _UnsetObservationLimit:
    pass


_UNSET_OBSERVATION_LIMIT = _UnsetObservationLimit()


def _finite_output(value: object) -> object:
    if isinstance(value, Fraction):
        if value.denominator == 1:
            return value.numerator
        try:
            displayed = float(value)
        except (OverflowError, TypeError, ValueError):
            return None
        return displayed if isfinite(displayed) else None
    if isinstance(value, float):
        return value if isfinite(value) else None
    if isinstance(value, dict):
        return {key: _finite_output(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_finite_output(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_finite_output(item) for item in value)
    return value


def _unavailable_variability(
    observation_count: int,
) -> dict[str, object]:
    return {
        "observation_count": observation_count,
        "price_mean": None,
        "price_median": None,
        "price_variance": None,
        "price_standard_deviation": None,
        "price_coefficient_of_variation": None,
        "price_mean_minus_median": None,
        "price_q1": None,
        "price_q3": None,
        "price_iqr": None,
    }


def _safe_distribution(prices: list[int]) -> dict[str, object]:
    try:
        return _finite_output(calculate_fare_distribution(prices))
    except (ArithmeticError, ValueError):
        return {
            "observation_count": len(prices),
            "price_min": min(prices) if prices else None,
            "price_max": max(prices) if prices else None,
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


def _range_unavailable(
    prices: list[int],
    *,
    scenario: str,
    excluded_count: int,
    outlier_analysis_available: bool,
    reason: str,
) -> dict[str, object]:
    return {
        "available": False,
        "unavailability_reason": reason,
        "scenario": scenario,
        "source_observation_count": len(prices)
        + (excluded_count if scenario == "outlier_excluded" else 0),
        "observation_count": len(prices),
        "excluded_outlier_count": excluded_count,
        "outlier_analysis_available": outlier_analysis_available,
        "binning": {
            "method": "unavailable",
            "bin_count": 0,
            "bin_width": None,
            "estimated_bin_width": None,
        },
        "bins": [],
        "inspection": None,
    }


def _calculate_scenario(
    prices: list[int],
    *,
    scenario: str,
    original_count: int,
    input_count: int,
    missing_count: int,
    invalid_count: int,
    excluded_count: int,
    outlier_analysis_available: bool,
    outlier_reason: str | None,
    outlier_evidence: dict[str, object],
    variability_result: dict[str, object] | None,
    selected_bin_index: int | None = None,
    inspection_limit: int = 100,
) -> dict[str, object]:
    observation_count = len(prices)
    if scenario == "original":
        descriptive_variability = variability_result
    else:
        try:
            descriptive_variability = (
                _calculate_descriptive_variability_for_valid_prices(prices)
            )
        except (ArithmeticError, ValueError):
            descriptive_variability = None

    scenario_variability = (
        dict(descriptive_variability)
        if descriptive_variability is not None
        else _unavailable_variability(observation_count)
    )
    scenario_variability.update(
        {
            "outlier_analysis_available": outlier_analysis_available,
            "outlier_lower_fence": outlier_evidence.get("lower_fence"),
            "outlier_upper_fence": outlier_evidence.get("upper_fence"),
            "low_outlier_count": outlier_evidence.get("low_count"),
            "high_outlier_count": outlier_evidence.get("high_count"),
            "total_outlier_count": outlier_evidence.get("total_count"),
            "low_outlier_percentage": outlier_evidence.get("low_percentage"),
            "high_outlier_percentage": outlier_evidence.get("high_percentage"),
            "total_outlier_percentage": outlier_evidence.get(
                "total_percentage"
            ),
            "outlier_analysis_unavailability_reason": outlier_reason,
            "outlier_scope": "original_cohort",
        }
    )

    try:
        range_result = _calculate_fare_range_explorer_for_valid_prices(
            prices,
            scenario=scenario,
            source_observation_count=original_count,
            excluded_outlier_count=excluded_count,
            outlier_analysis_available=outlier_analysis_available,
            selected_bin_index=selected_bin_index,
            inspection_limit=inspection_limit,
        )
        if any(
            isinstance(bound, Fraction)
            for bin_result in range_result["bins"]
            for bound in (
                bin_result["lower_bound"],
                bin_result["upper_bound"],
            )
        ) or isinstance(range_result["binning"]["bin_width"], Fraction):
            range_result = _range_unavailable(
                prices,
                scenario=scenario,
                excluded_count=excluded_count,
                outlier_analysis_available=outlier_analysis_available,
                reason="numeric_representation_unavailable",
            )
        else:
            range_result = _finite_output(range_result)
    except (ArithmeticError, ValueError) as error:
        if (
            selected_bin_index is not None
            and isinstance(error, ValueError)
            and str(error) == "selected_bin_index does not identify a bin"
        ):
            raise
        range_result = _range_unavailable(
            prices,
            scenario=scenario,
            excluded_count=excluded_count,
            outlier_analysis_available=outlier_analysis_available,
            reason="calculation_error",
        )

    try:
        intelligence = _calculate_fare_intelligence_for_valid_prices(
            prices,
            input_count=input_count,
            missing_count=missing_count,
            invalid_count=invalid_count,
            variability_result=(
                scenario_variability if descriptive_variability is not None else None
            ),
            canonical_outlier_evidence=outlier_evidence,
            outlier_scope="original_cohort",
        )
        intelligence = _finite_output(intelligence)
    except (ArithmeticError, ValueError):
        intelligence = _calculate_fare_intelligence_for_valid_prices(
            prices,
            input_count=input_count,
            missing_count=missing_count,
            invalid_count=invalid_count,
            variability_result=None,
            canonical_outlier_evidence=outlier_evidence,
            outlier_scope="original_cohort",
        )
        intelligence = _finite_output(intelligence)

    return {
        "observation_count": observation_count,
        "evidence_quality": {
            "category": _classify_evidence_quality(observation_count),
            "valid_observation_count": observation_count,
            "basis": "valid_observation_count",
        },
        "distribution": _safe_distribution(prices),
        "variability": _finite_output(scenario_variability),
        "range_explorer": range_result,
        "intelligence": intelligence,
    }


def calculate_fare_scenarios(
    prices: Iterable[object],
    *,
    inspect_scenario: str | None = None,
    inspect_bin: int | None = None,
    observation_limit: int | _UnsetObservationLimit = (
        _UNSET_OBSERVATION_LIMIT
    ),
) -> dict[str, object]:
    """Compare original and original-fence outlier-excluded fare cohorts."""
    inspection_requested = inspect_scenario is not None or inspect_bin is not None
    if (inspect_scenario is None) != (inspect_bin is None):
        raise ValueError("inspect_scenario and inspect_bin must be supplied together")
    if inspect_scenario is not None:
        if not isinstance(inspect_scenario, str):
            raise TypeError("inspect_scenario must be a string")
        if inspect_scenario not in ("original", "outlier_excluded"):
            raise ValueError(
                "inspect_scenario must be 'original' or 'outlier_excluded'"
            )
        if isinstance(inspect_bin, bool) or not isinstance(inspect_bin, Integral):
            raise TypeError("inspect_bin must be an integer")
        inspect_bin = int(inspect_bin)

    if observation_limit is _UNSET_OBSERVATION_LIMIT:
        effective_observation_limit = 25 if inspection_requested else 100
    else:
        if not inspection_requested:
            raise ValueError("observation_limit requires inspection")
        if isinstance(observation_limit, bool) or not isinstance(
            observation_limit, Integral
        ):
            raise TypeError("observation_limit must be an integer")
        effective_observation_limit = int(observation_limit)
        if not 1 <= effective_observation_limit <= 100:
            raise ValueError("observation_limit must be between 1 and 100")

    if inspect_bin is not None and inspect_bin < 0:
        raise ValueError("inspect_bin must be non-negative")

    original_prices: list[int] = []
    input_count = 0
    missing_count = 0
    invalid_count = 0
    for value in prices:
        input_count += 1
        price = _valid_price(value)
        if price is None:
            if value is None:
                missing_count += 1
            else:
                invalid_count += 1
        else:
            original_prices.append(price)

    original_count = len(original_prices)
    try:
        original_variability, exact_tukey = (
            _calculate_fare_variability_for_valid_prices(original_prices)
        )
    except (ArithmeticError, ValueError):
        original_variability = None
        exact_tukey = {"available": False}

    if original_count == 0:
        outlier_reason = "no_valid_observations"
    elif original_count < 20:
        outlier_reason = "insufficient_sample_size"
    else:
        outlier_reason = "calculation_error"

    analysis_available = False
    excluded_prices = original_prices
    outlier_evidence: dict[str, object] = {
        "available": False,
        "unavailability_reason": outlier_reason,
        "valid_observation_count": original_count,
        "lower_fence": None,
        "upper_fence": None,
        "low_count": None,
        "high_count": None,
        "total_count": None,
        "low_percentage": None,
        "high_percentage": None,
        "total_percentage": None,
    }

    if (
        original_count >= 20
        and original_variability is not None
        and original_variability.get("outlier_analysis_available") is True
        and exact_tukey.get("available") is True
    ):
        lower_fence = exact_tukey.get("lower_fence")
        upper_fence = exact_tukey.get("upper_fence")
        low_count = exact_tukey.get("low_count")
        high_count = exact_tukey.get("high_count")
        total_count = exact_tukey.get("total_count")
        if (
            isinstance(lower_fence, Fraction)
            and isinstance(upper_fence, Fraction)
            and lower_fence <= upper_fence
            and isinstance(low_count, int)
            and isinstance(high_count, int)
            and isinstance(total_count, int)
            and total_count == low_count + high_count
        ):
            candidate_excluded = [
                price
                for price in original_prices
                if lower_fence <= price <= upper_fence
            ]
            excluded_count = original_count - len(candidate_excluded)
            lower_display = original_variability.get("outlier_lower_fence")
            upper_display = original_variability.get("outlier_upper_fence")
            if (
                excluded_count == total_count
                and isinstance(lower_display, (int, float))
                and not isinstance(lower_display, bool)
                and isinstance(upper_display, (int, float))
                and not isinstance(upper_display, bool)
                and (
                    not isinstance(lower_display, float)
                    or isfinite(lower_display)
                )
                and (
                    not isinstance(upper_display, float)
                    or isfinite(upper_display)
                )
            ):
                analysis_available = True
                outlier_reason = None
                excluded_prices = candidate_excluded
                outlier_evidence = {
                    "available": True,
                    "unavailability_reason": None,
                    "valid_observation_count": original_count,
                    "lower_fence": lower_display,
                    "upper_fence": upper_display,
                    "low_count": low_count,
                    "high_count": high_count,
                    "total_count": total_count,
                    "low_percentage": 100.0 * low_count / original_count,
                    "high_percentage": 100.0 * high_count / original_count,
                    "total_percentage": 100.0 * total_count / original_count,
                }

    excluded_outlier_count = (
        original_count - len(excluded_prices) if analysis_available else 0
    )
    outlier_evidence["excluded_observation_count"] = excluded_outlier_count
    outlier_evidence["cohort_status"] = (
        "applied" if analysis_available else "not_applied"
    )
    outlier_evidence["cohort_reason"] = outlier_reason

    variability_reason = outlier_reason
    if original_variability is None:
        original_scenario_variability = None
    else:
        original_scenario_variability = dict(original_variability)

    original_scenario = _calculate_scenario(
        original_prices,
        scenario="original",
        original_count=original_count,
        input_count=input_count,
        missing_count=missing_count,
        invalid_count=invalid_count,
        excluded_count=excluded_outlier_count,
        outlier_analysis_available=analysis_available,
        outlier_reason=variability_reason,
        outlier_evidence=outlier_evidence,
        variability_result=original_scenario_variability,
        selected_bin_index=(
            inspect_bin if inspect_scenario == "original" else None
        ),
        inspection_limit=effective_observation_limit,
    )
    outlier_excluded_scenario = _calculate_scenario(
        excluded_prices,
        scenario="outlier_excluded",
        original_count=original_count,
        input_count=len(excluded_prices),
        missing_count=0,
        invalid_count=0,
        excluded_count=excluded_outlier_count,
        outlier_analysis_available=analysis_available,
        outlier_reason=variability_reason,
        outlier_evidence=outlier_evidence,
        variability_result=original_scenario_variability,
        selected_bin_index=(
            inspect_bin if inspect_scenario == "outlier_excluded" else None
        ),
        inspection_limit=effective_observation_limit,
    )

    return _finite_output(
        {
            "input_counts": {
                "input_count": input_count,
                "valid_original_count": original_count,
                "missing_count": missing_count,
                "invalid_count": invalid_count,
            },
            "outlier_exclusion": {
                "source_scenario": "original",
                "rule": "Tukey 1.5 × IQR",
                "quartile_method": "type_7",
                "analysis_available": analysis_available,
                "unavailability_reason": outlier_reason,
                "lower_fence": outlier_evidence["lower_fence"],
                "upper_fence": outlier_evidence["upper_fence"],
                "low_outlier_count": outlier_evidence["low_count"],
                "high_outlier_count": outlier_evidence["high_count"],
                "total_outlier_count": outlier_evidence["total_count"],
                "low_outlier_percentage": outlier_evidence[
                    "low_percentage"
                ],
                "high_outlier_percentage": outlier_evidence[
                    "high_percentage"
                ],
                "total_outlier_percentage": outlier_evidence[
                    "total_percentage"
                ],
                "excluded_observation_count": excluded_outlier_count,
                "cohort_status": outlier_evidence["cohort_status"],
                "cohort_reason": outlier_reason,
                "outlier_excluded_cohort_equals_original": (
                    excluded_prices == original_prices
                ),
            },
            "scenarios": {
                "original": original_scenario,
                "outlier_excluded": outlier_excluded_scenario,
            },
        }
    )