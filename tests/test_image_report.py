"""Tests for report image generation."""

import pytest

from PIL import Image

from src.image_report import (
    format_money,
    build_rows,
    row_color,
    render_report,
    WIDTH,
    HEADER_HEIGHT,
    ROW_HEIGHT,
    FOOTER_HEIGHT,
)

from src.google_sheets import demo_report


def sample_config():

    return {
        "entity_cells": {
            f"C{row}": f"Entity {row}"
            for row in [
                2, 3, 4, 7, 8,
                9, 10, 11, 18, 19
            ]
        },
        "group_cells": {
            f"C{row}": f"Group {row}"
            for row in [
                5, 12, 15, 16, 17, 22, 23, 25
            ]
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


@pytest.mark.parametrize(
    "cents,expected",
    [
        (0, "0.00"),
        (1, "0.01"),
        (100, "1.00"),
        (123456, "1,234.56"),
        (-123456, "-1,234.56"),
        (100000000, "1,000,000.00"),
    ],
)
def test_money_formatting(cents, expected):

    assert format_money(cents) == expected


def make_report():

    config = sample_config()

    report, _ = demo_report(config)

    report.update({
        "run_id": 1,
        "today_date": "2026-01-02",
        "yesterday_date": "2026-01-01",
        "metadata": {
            "generated_local":
                "2026-01-02 03:00:00 PM",
            "latest_sale_local":
                "2026-01-02 02:50:00 PM",
            "latest_return_date":
                "2026-01-01",
        },
    })

    return report, config


def test_report_row_count():

    report, config = make_report()

    rows = build_rows(report, config)

    assert len(rows) == 25


def test_financial_cell_count():

    report, config = make_report()

    rows = build_rows(report, config)

    count = sum(
        len(row["amounts"])
        for row in rows
        if row["amounts"] is not None
    )

    assert count == 54


def test_all_delta_values():

    report, config = make_report()

    rows = build_rows(report, config)

    for row in rows:

        if row["amounts"] is not None:

            today, yesterday, delta = row["amounts"]

            assert today - yesterday == delta


def test_grand_total():

    report, config = make_report()

    rows = build_rows(report, config)

    for column in range(3):

        assert rows[24]["amounts"][column] == (
            rows[21]["amounts"][column]
            + rows[22]["amounts"][column]
        )


def test_grand_total_color():

    assert row_color(25) == "#3C78D8"


def test_blank_row_color():

    assert row_color(6) == "#FFFFFF"


def test_render_png(tmp_path):

    report, config = make_report()

    rows = build_rows(report, config)

    path = tmp_path / "test_report.png"

    result = render_report(rows, report, path)

    assert result.exists()

    with Image.open(result) as image:

        assert image.format == "PNG"

        assert image.size == (
            WIDTH,
            HEADER_HEIGHT
            + 25 * ROW_HEIGHT
            + FOOTER_HEIGHT,
        )

        image.verify()


def test_image_file_not_empty(tmp_path):

    report, config = make_report()

    rows = build_rows(report, config)

    path = render_report(
        rows,
        report,
        tmp_path / "test_report.png",
    )

    assert path.stat().st_size > 0


def test_regenerate_image(tmp_path):

    report, config = make_report()

    rows = build_rows(report, config)

    path = tmp_path / "test_report.png"

    render_report(rows, report, path)
    render_report(rows, report, path)

    assert path.exists()

    assert list(tmp_path.glob("*.png")) == [path]
