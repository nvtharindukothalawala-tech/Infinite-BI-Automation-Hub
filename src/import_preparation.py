"""Safe preparation of SOP sales export records."""

import pandas as pd


SUMMARY_LABELS = frozenset({
    "page total",
    "grand total",
})


def is_blank(value):
    """Recognize missing and empty source values."""

    if isinstance(value, str):
        return not value.strip()

    return bool(pd.isna(value))


def is_sales_summary(row):
    """Identify known non-transaction summary rows."""

    label = str(row["Bill No"]).strip().casefold()

    if label not in SUMMARY_LABELS:
        return False

    return all(
        is_blank(row[column])
        for column in (
            "Location",
            "Product",
            "Date",
        )
    )


def prepare_sales_rows(dataframe):
    """Remove verified summary rows without changing transactions."""

    required = {
        "Bill No",
        "Location",
        "Product",
        "Date",
    }

    if not required.issubset(dataframe.columns):
        raise ValueError(
            "Sales summary validation requires the standard schema."
        )

    summary_mask = dataframe.apply(
        is_sales_summary,
        axis=1,
    ).astype(bool)

    removed = int(summary_mask.sum())

    prepared = dataframe.loc[
        ~summary_mask
    ].copy(deep=True)

    prepared = prepared.reset_index(drop=True)

    if len(prepared) + removed != len(dataframe):
        raise ValueError(
            "Sales row reconciliation failed."
        )

    expected = dataframe.loc[
        ~summary_mask
    ].reset_index(drop=True)

    pd.testing.assert_frame_equal(
        prepared,
        expected,
    )

    return prepared, removed
