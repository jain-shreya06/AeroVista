from __future__ import annotations

import pandas as pd

from ..data.ingestion import (
    OPERATIONAL_NUMERIC_COLUMNS,
    validate_us_delay_frame,
)


def clean_us_delay_data(source_frame: pd.DataFrame) -> pd.DataFrame:
    """Return a copied US delay frame with operational missingness indicators.

    The source schema and audited data profile are validated before copying.
    All original columns, values, order, and index are preserved.
    """
    if not isinstance(source_frame, pd.DataFrame):
        raise TypeError("source_frame must be a pandas DataFrame.")

    validate_us_delay_frame(source_frame)
    processed = source_frame.copy(deep=True)

    missing_field_counts = source_frame[
        list(OPERATIONAL_NUMERIC_COLUMNS)
    ].isna().sum(axis=1)
    all_operational_fields_missing = missing_field_counts.eq(
        len(OPERATIONAL_NUMERIC_COLUMNS)
    )

    processed["all_operational_fields_missing"] = (
        all_operational_fields_missing.to_numpy(dtype=bool)
    )
    processed["operational_missing_field_count"] = (
        missing_field_counts.to_numpy(dtype="int64")
    )

    return processed
