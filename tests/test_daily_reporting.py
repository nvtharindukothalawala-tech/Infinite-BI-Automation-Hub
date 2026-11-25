"""Tests for daily revenue and Excel comparisons."""

import pytest

from src.revenue import RevenueMetrics
from src.daily_revenue import compare_metrics

from src.excel_report import (
    build_cell_values,
    build_formulas,
    verify_formula_totals,
    ExcelReportError,
)


def metrics(sales=0, returns=0):

    return RevenueMetrics(
        gross_sales_cents=sales,
        returns_cents=returns,
    )


@pytest.mark.parametrize(
    "today,yesterday,expected",
    [
        (15000, 10000, 5000),
        (10000, 15000, -5000),
        (10000, 10000, 0),
        (0, 10000, -10000),
        (10000, 0, 10000),
        (0, 0, 0),
    ],
)
def test_daily_delta(today, yesterday, expected):

    result = compare_metrics(
        metrics(today),
        metrics(yesterday),
    )

    assert result["today_cents"] == today
    assert result["yesterday_cents"] == yesterday
    assert result["delta_cents"] == expected


def test_returns_deducted():

    result = compare_metrics(
        metrics(20000, 3000),
        metrics(15000, 2000),
    )

    assert result["today_cents"] == 17000
    assert result["yesterday_cents"] == 13000
    assert result["delta_cents"] == 4000


def test_returns_only_day():

    result = compare_metrics(
        metrics(0, 5000),
        metrics(10000, 0),
    )

    assert result["today_cents"] == -5000
    assert result["delta_cents"] == -15000


def sample_config():

    return {
        "entity_cells": {
            "C2": "Entity A",
        },
        "group_cells": {
            "C5": "Group A",
        },
        "formula_cells": {
            "C5": "=SUM(C2:C4)",
        },
        "comparison_columns": {
            "C": "today_cents",
            "D": "yesterday_cents",
            "E": "delta_cents",
        },
    }


def sample_report():

    return {
        "entities": {
            "Entity A": {
                "today_cents": 10000,
                "yesterday_cents": 8000,
                "delta_cents": 2000,
            }
        },
        "groups": {
            "Group A": {
                "today_cents": 10000,
                "yesterday_cents": 8000,
                "delta_cents": 2000,
            }
        },
    }


def test_excel_column_mapping():

    values = build_cell_values(
        sample_report(),
        sample_config(),
    )

    assert values["C2"] == 10000
    assert values["D2"] == 8000
    assert values["E2"] == 2000

    assert values["C5"] == 10000
    assert values["D5"] == 8000
    assert values["E5"] == 2000


def test_invalid_delta_rejected():

    report = sample_report()

    report["entities"]["Entity A"][
        "delta_cents"
    ] = 999

    with pytest.raises(ExcelReportError):

        build_cell_values(
            report,
            sample_config(),
        )


def test_unknown_entity_rejected():

    report = sample_report()

    report["entities"] = {}

    with pytest.raises(ExcelReportError):

        build_cell_values(
            report,
            sample_config(),
        )


def test_unknown_group_rejected():

    report = sample_report()

    report["groups"] = {}

    with pytest.raises(ExcelReportError):

        build_cell_values(
            report,
            sample_config(),
        )


def test_excel_formulas():

    formulas = build_formulas(sample_config())

    assert formulas["C5"] == "=SUM(C2:C4)"
    assert formulas["D5"] == "=SUM(D2:D4)"
    assert formulas["E2"] == "=C2-D2"
    assert formulas["E5"] == "=C5-D5"


def valid_subtotals():

    base_rows = [
        2, 3, 4, 7, 8, 9,
        10, 11, 17, 18, 19,
    ]

    checks = {
        5: [2, 3, 4],
        12: [7, 8, 9, 10, 11],
        15: [12, 4],
        16: [2, 3],
        22: [5, 12],
        23: [17, 18, 19],
        25: [22, 23],
    }

    values = {}

    for col, amount in [
        ("C", 10000),
        ("D", 8000),
        ("E", 2000),
    ]:

        for row in base_rows:

            values[f"{col}{row}"] = amount

        for target, members in checks.items():

            values[f"{col}{target}"] = sum(
                values[f"{col}{row}"]
                for row in members
            )

    return values


def test_subtotals_reconcile():

    assert verify_formula_totals(
        valid_subtotals(),
        {},
    )


@pytest.mark.parametrize(
    "cell",
    ["C25", "D25", "E25", "C5", "D12", "E23"],
)
def test_incorrect_subtotal_rejected(cell):

    values = valid_subtotals()

    values[cell] += 1

    with pytest.raises(ExcelReportError):

        verify_formula_totals(
            values,
            {},
        )
