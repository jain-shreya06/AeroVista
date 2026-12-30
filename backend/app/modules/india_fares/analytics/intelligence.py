from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from fractions import Fraction
from math import isfinite
from numbers import Integral, Real

from .distribution import _valid_price
from .variability import calculate_fare_variability


def _classify_evidence_quality(valid_count: int) -> str:
    if valid_count == 0:
        return "No data"
    if valid_count == 1:
        return "Insufficient"
    if valid_count <= 4:
        return "Very limited"
    if valid_count <= 19:
        return "Limited"
    if valid_count <= 29:
        return "Exploratory"
    if valid_count <= 99:
        return "Moderate"
    return "Stronger evidence"


def _finite_number(value: object) -> int | float | None:
    if isinstance(value, bool) or not isinstance(value, Real):
        return None
    if isinstance(value, Integral):
        return int(value)
    try:
        number = float(value)
    except (OverflowError, TypeError, ValueError):
        return None
    return number if isfinite(number) else None


def _nonnegative_integer(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, Integral):
        return None
    integer = int(value)
    return integer if integer >= 0 else None


def _fraction(value: int | float) -> Fraction:
    if isinstance(value, int):
        return Fraction(value)
    return Fraction.from_float(value)


def _safe_ratio(numerator: int | float, denominator: int | float) -> float | None:
    if denominator == 0:
        return None
    try:
        result = float(_fraction(numerator) / _fraction(denominator))
    except (OverflowError, TypeError, ValueError, ZeroDivisionError):
        return None
    return result if isfinite(result) else None


def _format_number(value: int | float) -> str:
    if isinstance(value, int):
        return str(value)
    return format(value, ".6g")


def _unavailability_message(reason: str) -> str:
    messages = {
        "no_valid_observations": "there are no valid fare observations",
        "insufficient_sample_size": "fewer than 20 valid fare observations are available",
        "calculation_error": "a required calculation could not be completed safely",
        "zero_iqr": "the interquartile range is zero",
        "non_positive_mean": "the mean is not positive",
    }
    return messages.get(reason, "the required calculation is unavailable")


def _calculate_fare_intelligence_for_valid_prices(
    valid_prices: list[int],
    *,
    input_count: int,
    missing_count: int,
    invalid_count: int,
    variability_result: dict[str, object] | None,
    canonical_outlier_evidence: dict[str, object] | None = None,
    outlier_scope: str = "input_cohort",
) -> dict[str, object]:
    """Calculate intelligence for a prepared cohort and supplied metrics."""
    valid_count = len(valid_prices)
    excluded_count = missing_count + invalid_count

    no_data_reason = "no_valid_observations" if valid_count == 0 else None
    calculation_reason = "calculation_error" if variability_result is None else None

    # Keep the existing Tukey result separate from the other variability metrics.
    outlier_available = False
    outlier_reason: str | None = no_data_reason
    outlier_lower_fence: int | float | None = None
    outlier_upper_fence: int | float | None = None
    low_outlier_count: int | None = None
    high_outlier_count: int | None = None
    total_outlier_count: int | None = None
    low_outlier_percentage: float | None = None
    high_outlier_percentage: float | None = None
    total_outlier_percentage: float | None = None

    outlier_source_count = valid_count
    outlier_variability_result = variability_result
    if canonical_outlier_evidence is not None:
        canonical_count = _nonnegative_integer(
            canonical_outlier_evidence.get("valid_observation_count")
        )
        if canonical_count is not None:
            outlier_source_count = canonical_count
        outlier_variability_result = {
            "outlier_analysis_available": canonical_outlier_evidence.get(
                "available"
            ),
            "outlier_lower_fence": canonical_outlier_evidence.get(
                "lower_fence"
            ),
            "outlier_upper_fence": canonical_outlier_evidence.get(
                "upper_fence"
            ),
            "low_outlier_count": canonical_outlier_evidence.get("low_count"),
            "high_outlier_count": canonical_outlier_evidence.get("high_count"),
            "total_outlier_count": canonical_outlier_evidence.get(
                "total_count"
            ),
            "low_outlier_percentage": canonical_outlier_evidence.get(
                "low_percentage"
            ),
            "high_outlier_percentage": canonical_outlier_evidence.get(
                "high_percentage"
            ),
            "total_outlier_percentage": canonical_outlier_evidence.get(
                "total_percentage"
            ),
        }

    if canonical_outlier_evidence is not None and canonical_outlier_evidence.get(
        "available"
    ) is not True:
        outlier_reason = canonical_outlier_evidence.get(
            "unavailability_reason"
        )
    elif outlier_source_count > 0 and outlier_source_count < 20:
        outlier_reason = "insufficient_sample_size"
    elif outlier_source_count >= 20:
        outlier_reason = calculation_reason or "calculation_error"
        if (
            outlier_variability_result is not None
            and outlier_variability_result.get("outlier_analysis_available")
            is True
        ):
            lower_fence = _finite_number(
                outlier_variability_result.get("outlier_lower_fence")
            )
            upper_fence = _finite_number(
                outlier_variability_result.get("outlier_upper_fence")
            )
            low_count = _nonnegative_integer(
                outlier_variability_result.get("low_outlier_count")
            )
            high_count = _nonnegative_integer(
                outlier_variability_result.get("high_outlier_count")
            )
            total_count = _nonnegative_integer(
                outlier_variability_result.get("total_outlier_count")
            )
            low_percentage = _finite_number(
                outlier_variability_result.get("low_outlier_percentage")
            )
            high_percentage = _finite_number(
                outlier_variability_result.get("high_outlier_percentage")
            )
            total_percentage = _finite_number(
                outlier_variability_result.get("total_outlier_percentage")
            )
            if (
                lower_fence is not None
                and upper_fence is not None
                and lower_fence <= upper_fence
                and low_count is not None
                and high_count is not None
                and total_count == low_count + high_count
                and total_count <= outlier_source_count
                and low_percentage is not None
                and high_percentage is not None
                and total_percentage is not None
                and 0 <= low_percentage <= 100
                and 0 <= high_percentage <= 100
                and 0 <= total_percentage <= 100
            ):
                if canonical_outlier_evidence is not None and (
                    low_percentage
                    != 100.0 * low_count / outlier_source_count
                    or high_percentage
                    != 100.0 * high_count / outlier_source_count
                    or total_percentage
                    != 100.0 * total_count / outlier_source_count
                ):
                    outlier_reason = "calculation_error"
                else:
                    outlier_available = True
                    outlier_reason = None
                    outlier_lower_fence = lower_fence
                    outlier_upper_fence = upper_fence
                    low_outlier_count = low_count
                    high_outlier_count = high_count
                    total_outlier_count = total_count
                    low_outlier_percentage = float(low_percentage)
                    high_outlier_percentage = float(high_percentage)
                    total_outlier_percentage = float(total_percentage)

    mean = (
        _finite_number(variability_result.get("price_mean"))
        if variability_result is not None
        else None
    )
    median = (
        _finite_number(variability_result.get("price_median"))
        if variability_result is not None
        else None
    )
    signed_difference = (
        _finite_number(variability_result.get("price_mean_minus_median"))
        if variability_result is not None
        else None
    )
    iqr = (
        _finite_number(variability_result.get("price_iqr"))
        if variability_result is not None
        else None
    )
    absolute_difference = (
        abs(signed_difference) if signed_difference is not None else None
    )
    mean_median_available = (
        valid_count > 0
        and mean is not None
        and median is not None
        and signed_difference is not None
        and absolute_difference is not None
    )
    mean_median_reason = (
        no_data_reason
        if valid_count == 0
        else None
        if mean_median_available
        else "calculation_error"
    )

    difference_in_iqr_units: float | None = None
    normalization_reason: str | None = None
    if mean_median_available:
        if iqr is None or iqr < 0:
            normalization_reason = "calculation_error"
        elif iqr == 0:
            normalization_reason = "zero_iqr"
        else:
            difference_in_iqr_units = _safe_ratio(absolute_difference, iqr)
            if difference_in_iqr_units is None:
                normalization_reason = "calculation_error"

    variance = (
        _finite_number(variability_result.get("price_variance"))
        if variability_result is not None
        else None
    )
    standard_deviation = (
        _finite_number(variability_result.get("price_standard_deviation"))
        if variability_result is not None
        else None
    )
    coefficient_of_variation = (
        _finite_number(
            variability_result.get("price_coefficient_of_variation")
        )
        if variability_result is not None
        else None
    )
    variability_available = (
        valid_count > 0
        and variance is not None
        and variance >= 0
        and standard_deviation is not None
        and standard_deviation >= 0
        and iqr is not None
        and iqr >= 0
    )
    variability_reason = (
        no_data_reason
        if valid_count == 0
        else None
        if variability_available
        else "calculation_error"
    )
    coefficient_reason: str | None = None
    if valid_count == 0:
        coefficient_reason = "no_valid_observations"
    elif mean is None:
        coefficient_reason = "calculation_error"
    elif mean <= 0:
        coefficient_reason = "non_positive_mean"
    elif coefficient_of_variation is None:
        coefficient_reason = "calculation_error"

    fare_counts = Counter(valid_prices)
    distinct_fare_count = len(fare_counts)
    largest_exact_fare_count = max(fare_counts.values(), default=0)
    concentration_index: float | None = None
    effective_distinct_fare_count: float | None = None
    largest_exact_fare_percentage: float | None = None
    if valid_count == 0:
        concentration_available = False
        concentration_reason = "no_valid_observations"
    else:
        squared_count_sum = sum(count * count for count in fare_counts.values())
        concentration_index = _safe_ratio(
            squared_count_sum, valid_count * valid_count
        )
        effective_distinct_fare_count = _safe_ratio(
            valid_count * valid_count, squared_count_sum
        )
        largest_exact_fare_percentage = _safe_ratio(
            largest_exact_fare_count * 100, valid_count
        )
        concentration_available = all(
            value is not None
            for value in (
                concentration_index,
                effective_distinct_fare_count,
                largest_exact_fare_percentage,
            )
        )
        concentration_reason = (
            None if concentration_available else "calculation_error"
        )

    evidence_quality = _classify_evidence_quality(valid_count)
    metrics: dict[str, object] = {
        "outliers": {
            "available": outlier_available,
            "unavailability_reason": outlier_reason,
            "scope": outlier_scope,
            "valid_observation_count": outlier_source_count,
            "rule": "Tukey 1.5 × IQR",
            "lower_fence": outlier_lower_fence,
            "upper_fence": outlier_upper_fence,
            "low_count": low_outlier_count,
            "high_count": high_outlier_count,
            "total_count": total_outlier_count,
            "low_percentage": low_outlier_percentage,
            "high_percentage": high_outlier_percentage,
            "total_percentage": total_outlier_percentage,
        },
        "mean_median": {
            "available": mean_median_available,
            "unavailability_reason": mean_median_reason,
            "mean": mean if mean_median_available else None,
            "median": median if mean_median_available else None,
            "signed_difference": (
                signed_difference if mean_median_available else None
            ),
            "absolute_difference": (
                absolute_difference if mean_median_available else None
            ),
            "difference_in_iqr_units": difference_in_iqr_units,
            "assessment": "not_classified",
        },
        "variability": {
            "available": variability_available,
            "unavailability_reason": variability_reason,
            "variance": variance if variability_available else None,
            "standard_deviation": (
                standard_deviation if variability_available else None
            ),
            "coefficient_of_variation": (
                coefficient_of_variation
                if variability_available and coefficient_reason is None
                else None
            ),
            "coefficient_of_variation_unavailability_reason": (
                coefficient_reason
                if coefficient_reason is not None
                else None
            ),
            "iqr": iqr if variability_available else None,
            "assessment": "not_classified",
        },
        "concentration": {
            "available": concentration_available,
            "unavailability_reason": concentration_reason,
            "method": "exact_fare_hhi",
            "index": concentration_index,
            "effective_distinct_fare_count": effective_distinct_fare_count,
            "distinct_fare_count": distinct_fare_count,
            "largest_exact_fare_count": largest_exact_fare_count,
            "largest_exact_fare_percentage": largest_exact_fare_percentage,
            "assessment": "not_classified",
        },
    }

    insights: list[dict[str, object]] = [
        {
            "code": "evidence_quality",
            "status": "descriptive",
            "message": (
                f"{valid_count} valid fare observations fall in the "
                f"{evidence_quality} evidence-quality tier."
            ),
            "evidence": {
                "valid_observation_count": valid_count,
                "category": evidence_quality,
                "basis": "valid_observation_count",
            },
        },
        {
            "code": "data_quality",
            "status": "descriptive",
            "message": (
                f"{missing_count} missing and {invalid_count} invalid "
                "observations were excluded from calculations."
            ),
            "evidence": {
                "input_count": input_count,
                "valid_count": valid_count,
                "missing_count": missing_count,
                "invalid_count": invalid_count,
                "excluded_count": excluded_count,
            },
        },
    ]

    if outlier_available:
        outlier_status = "finding"
        if total_outlier_count:
            outlier_population = (
                "the original cohort"
                if outlier_scope == "original_cohort"
                else "the input cohort"
            )
            outlier_message = (
                "The Tukey 1.5 × IQR rule identified "
                f"{total_outlier_count} outlier observation(s) "
                f"({_format_number(total_outlier_percentage)}% of valid fares "
                f"in {outlier_population})."
            )
        else:
            outlier_message = (
                "No outliers were detected by the Tukey 1.5 × IQR rule."
            )
        outlier_evidence: dict[str, int | float | str | None] = {
            "valid_observation_count": outlier_source_count,
            "scope": outlier_scope,
            "rule": "Tukey 1.5 × IQR",
            "lower_fence": outlier_lower_fence,
            "upper_fence": outlier_upper_fence,
            "low_count": low_outlier_count,
            "high_count": high_outlier_count,
            "total_count": total_outlier_count,
            "low_percentage": low_outlier_percentage,
            "high_percentage": high_outlier_percentage,
            "total_percentage": total_outlier_percentage,
        }
    else:
        outlier_status = "unavailable"
        outlier_message = (
            "Tukey outlier analysis is unavailable: "
            f"{_unavailability_message(outlier_reason or 'calculation_error')}."
        )
        outlier_evidence = {
            "valid_observation_count": outlier_source_count,
            "scope": outlier_scope,
            "reason": outlier_reason or "calculation_error",
            "rule": "Tukey 1.5 × IQR",
        }
    insights.append(
        {
            "code": "outliers",
            "status": outlier_status,
            "message": outlier_message,
            "evidence": outlier_evidence,
        }
    )

    if mean_median_available:
        if signed_difference > 0:
            direction = "above"
        elif signed_difference < 0:
            direction = "below"
        else:
            direction = "equal to"
        mean_median_message = (
            f"The mean ({_format_number(mean)}) is {direction} the median "
            f"({_format_number(median)}); the signed difference is "
            f"{_format_number(signed_difference)}."
        )
        if difference_in_iqr_units is None:
            mean_median_message += (
                " IQR-normalized difference is unavailable: "
                f"{_unavailability_message(normalization_reason or 'calculation_error')}."
            )
        else:
            mean_median_message += (
                " The absolute difference is "
                f"{_format_number(difference_in_iqr_units)} IQR units."
            )
        mean_median_evidence: dict[str, int | float | str | None] = {
            "mean": mean,
            "median": median,
            "signed_difference": signed_difference,
            "absolute_difference": absolute_difference,
            "iqr": iqr,
            "difference_in_iqr_units": difference_in_iqr_units,
            "normalization_unavailability_reason": normalization_reason,
        }
        mean_median_status = "descriptive"
    else:
        mean_median_status = "unavailable"
        mean_median_message = (
            "Mean–median comparison is unavailable: "
            f"{_unavailability_message(mean_median_reason or 'calculation_error')}."
        )
        mean_median_evidence = {
            "valid_observation_count": valid_count,
            "reason": mean_median_reason or "calculation_error",
        }
    insights.append(
        {
            "code": "mean_median",
            "status": mean_median_status,
            "message": mean_median_message,
            "evidence": mean_median_evidence,
        }
    )

    if variability_available:
        variability_message = (
            f"Population variance is {_format_number(variance)} and "
            f"standard deviation is {_format_number(standard_deviation)}."
        )
        if coefficient_reason is None:
            variability_message += (
                " Coefficient of variation is "
                f"{_format_number(coefficient_of_variation)}."
            )
        else:
            variability_message += (
                " Coefficient of variation is unavailable: "
                f"{_unavailability_message(coefficient_reason)}."
            )
        variability_evidence: dict[str, int | float | str | None] = {
            "valid_observation_count": valid_count,
            "variance": variance,
            "standard_deviation": standard_deviation,
            "coefficient_of_variation": (
                coefficient_of_variation if coefficient_reason is None else None
            ),
            "coefficient_of_variation_unavailability_reason": coefficient_reason,
            "iqr": iqr,
        }
        variability_status = "descriptive"
    else:
        variability_status = "unavailable"
        variability_message = (
            "Population variability metrics are unavailable: "
            f"{_unavailability_message(variability_reason or 'calculation_error')}."
        )
        variability_evidence = {
            "valid_observation_count": valid_count,
            "reason": variability_reason or "calculation_error",
        }
    insights.append(
        {
            "code": "variability",
            "status": variability_status,
            "message": variability_message,
            "evidence": variability_evidence,
        }
    )

    if concentration_available:
        concentration_message = (
            f"Exact-fare HHI is {_format_number(concentration_index)}; its "
            "reciprocal effective distinct-fare count is "
            f"{_format_number(effective_distinct_fare_count)}, and the largest "
            "exact-fare share is "
            f"{_format_number(largest_exact_fare_percentage)}%."
        )
        concentration_evidence: dict[str, int | float | str | None] = {
            "valid_observation_count": valid_count,
            "index": concentration_index,
            "effective_distinct_fare_count": effective_distinct_fare_count,
            "distinct_fare_count": distinct_fare_count,
            "largest_exact_fare_count": largest_exact_fare_count,
            "largest_exact_fare_percentage": largest_exact_fare_percentage,
        }
        concentration_status = "descriptive"
    else:
        concentration_status = "unavailable"
        concentration_message = (
            "Exact-fare concentration is unavailable: "
            f"{_unavailability_message(concentration_reason or 'calculation_error')}."
        )
        concentration_evidence = {
            "valid_observation_count": valid_count,
            "distinct_fare_count": distinct_fare_count,
            "largest_exact_fare_count": largest_exact_fare_count,
            "reason": concentration_reason or "calculation_error",
        }
    insights.append(
        {
            "code": "concentration",
            "status": concentration_status,
            "message": concentration_message,
            "evidence": concentration_evidence,
        }
    )

    return {
        "observation_counts": {
            "input_count": input_count,
            "valid_count": valid_count,
            "missing_count": missing_count,
            "invalid_count": invalid_count,
            "excluded_count": excluded_count,
        },
        "evidence_quality": {
            "category": evidence_quality,
            "valid_observation_count": valid_count,
            "basis": "valid_observation_count",
        },
        "metrics": metrics,
        "insights": insights,
    }


def calculate_fare_intelligence(
    prices: Iterable[object],
) -> dict[str, object]:
    """Summarize fare evidence using deterministic descriptive calculations."""
    valid_prices: list[int] = []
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
            valid_prices.append(price)

    try:
        variability_result: dict[str, object] | None = calculate_fare_variability(
            valid_prices
        )
    except (ArithmeticError, ValueError):
        variability_result = None

    return _calculate_fare_intelligence_for_valid_prices(
        valid_prices,
        input_count=input_count,
        missing_count=missing_count,
        invalid_count=invalid_count,
        variability_result=variability_result,
    )