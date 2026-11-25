"""Unit tests for Google Sheets reporting integration."""

import pytest

from src.google_sheets import (
    GoogleSheetsError,
    get_spreadsheet_id,
    build_report_rows,
    build_format_requests,
    demo_report,
    normalize_rows,
    rgb,
)


def sample_config():

    entity_rows = [
        2, 3, 4, 7, 8, 9, 10, 11, 18, 19
    ]

    group_rows = [
        5, 12, 15, 16, 17, 22, 23, 25
    ]

    return {
        "entity_cells": {
            f"C{row}": f"Entity {row}"
            for row in entity_rows
        },
        "group_cells": {
            f"C{row}": f"Group {row}"
            for row in group_rows
        },
        "formula_cells": {
            "C5": "=SUM(C2:C4)",
            "C12": "=SUM(C7:C11)",
            "C15": "=C12+C4",
            "C16": "=C2+C3",
            "C22": "=C5+C12",
            "C23": "=C17+C18+C19",
            "C25": "=C22+C23",
        },
        "comparison_columns": {
            "C": "today_cents",
            "D": "yesterday_cents",
            "E": "delta_cents",
        },
    }


def test_valid_spreadsheet_url():

    url = (
        "https://docs.google.com/"
        "spreadsheets/d/test_id-123/edit"
    )

    assert get_spreadsheet_id(url) == "test_id-123"


@pytest.mark.parametrize(
    "url",
    [
        "",
        "https://example.com",
        "https://docs.google.com/document/d/test/edit",
        "http://docs.google.com/spreadsheets/d/test/edit",
    ],
)
def test_invalid_spreadsheet_url(url):

    with pytest.raises(GoogleSheetsError):
        get_spreadsheet_id(url)


def test_report_dimensions():

    config = sample_config()
    report, labels = demo_report(config)

    rows = build_report_rows(
        report, config, labels, "TEST"
    )

    assert len(rows) == 25
    assert all(len(row) == 5 for row in rows)


def test_report_headers():

    config = sample_config()
    report, labels = demo_report(config)

    rows = build_report_rows(
        report, config, labels, "TEST"
    )

    assert rows[0][1] == "TEST"
    assert rows[0][2] == "Today's Revenue"
    assert rows[0][3] == "Yesterday Revenue"
    assert rows[0][4] == "Delta"


def test_financial_cell_count():

    config = sample_config()
    report, labels = demo_report(config)

    rows = build_report_rows(
        report, config, labels, "TEST"
    )

    amounts = [
        value
        for row in rows
        for value in row[2:]
        if isinstance(value, (int, float))
    ]

    assert len(amounts) == 54


def test_grand_total_reconciliation():

    config = sample_config()
    report, labels = demo_report(config)

    rows = build_report_rows(
        report, config, labels, "TEST"
    )

    for column in [2, 3, 4]:

        assert rows[24][column] == (
            rows[21][column]
            + rows[22][column]
        )


def test_all_delta_values():

    config = sample_config()
    report, labels = demo_report(config)

    rows = build_report_rows(
        report, config, labels, "TEST"
    )

    for row in rows:

        if isinstance(row[2], (int, float)):

            assert row[4] == pytest.approx(
                row[2] - row[3]
            )


def test_demo_contains_negative_delta():

    config = sample_config()
    report, labels = demo_report(config)

    rows = build_report_rows(
        report, config, labels, "TEST"
    )

    assert any(
        isinstance(row[4], (int, float))
        and row[4] < 0
        for row in rows
    )


def test_demo_contains_positive_delta():

    config = sample_config()
    report, labels = demo_report(config)

    rows = build_report_rows(
        report, config, labels, "TEST"
    )

    assert any(
        isinstance(row[4], (int, float))
        and row[4] > 0
        for row in rows
    )


def test_normalize_missing_rows():

    rows = normalize_rows([["TEST"]])

    assert len(rows) == 25
    assert rows[0] == ["TEST", "", "", "", ""]
    assert rows[24] == [""] * 5


def test_normalize_invalid_width():

    with pytest.raises(GoogleSheetsError):

        normalize_rows([[1, 2, 3, 4, 5, 6]])


def test_rgb_white():

    assert rgb("FFFFFF") == {
        "red": 1.0,
        "green": 1.0,
        "blue": 1.0,
    }


def test_rgb_black():

    assert rgb("000000") == {
        "red": 0.0,
        "green": 0.0,
        "blue": 0.0,
    }


def test_format_requests():

    requests = build_format_requests(123)

    assert len(requests) > 0

    assert any(
        "repeatCell" in request
        for request in requests
    )


def test_column_width_requests():

    requests = build_format_requests(123)

    widths = [
        request["updateDimensionProperties"]
        for request in requests
        if "updateDimensionProperties" in request
    ]

    assert len(widths) == 5

    assert all(
        item["range"]["sheetId"] == 123
        for item in widths
    )


def test_formatting_target_sheet():

    requests = build_format_requests(123)

    for request in requests:

        operation = next(iter(request.values()))

        assert operation["range"]["sheetId"] == 123
