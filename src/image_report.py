"""Generate daily revenue report images locally."""

import argparse
import os
import tempfile

from contextlib import closing
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from src.database import connect_database
from src.daily_revenue import build_daily_comparison

from src.excel_report import (
    load_excel_config,
    build_cell_values,
    verify_formula_totals,
)


ROOT = Path(__file__).resolve().parents[1]

OUTPUT_DIR = ROOT / "output/images"

WIDTH = 1600
ROW_HEIGHT = 56
HEADER_HEIGHT = 280
FOOTER_HEIGHT = 220
MARGIN = 24

COLUMNS = [24, 644, 954, 1264, 1576]


class ImageReportError(ValueError):
    """Raised when report image validation fails."""


def get_font(size, bold=False):

    filename = "arialbd.ttf" if bold else "arial.ttf"

    font_path = (
        Path(os.environ.get("WINDIR", "C:/Windows"))
        / "Fonts"
        / filename
    )

    try:
        return ImageFont.truetype(str(font_path), size)
    except OSError:
        return ImageFont.load_default(size=size)


def format_money(cents):

    sign = "-" if cents < 0 else ""

    whole, fraction = divmod(abs(cents), 100)

    return f"{sign}{whole:,}.{fraction:02d}"


def build_rows(report, config):

    values = build_cell_values(report, config)

    verify_formula_totals(values, config)

    rows = [
        {
            "label": "",
            "amounts": None,
        }
        for _ in range(25)
    ]

    rows[13]["label"] = "TOTAL BY BRAND:"
    rows[20]["label"] = "SECTOR:"

    assignments = {
        **config["entity_cells"],
        **config["group_cells"],
    }

    for cell, name in assignments.items():

        row = int(cell[1:])

        rows[row - 1] = {
            "label": name,
            "amounts": [
                values[f"{column}{row}"]
                for column in ["C", "D", "E"]
            ],
        }

    return rows


def row_color(row):

    colors = {
        2: "#D9D9D9",
        3: "#CFE2F3",
        4: "#FFE599",
        5: "#FFFF00",
        7: "#F9CB9C",
        8: "#CFE2F3",
        9: "#EAD1DC",
        10: "#FFF2CC",
        11: "#D9EAD3",
        12: "#FFFF00",
        15: "#D9D9D9",
        16: "#D9D9D9",
        17: "#C9DAF8",
        18: "#F4CCCC",
        19: "#FFE599",
        22: "#A64D79",
        23: "#666666",
        25: "#3C78D8",
    }

    return colors.get(row, "#FFFFFF")


def draw_cell(
    draw,
    bounds,
    text,
    background,
    foreground="#111111",
    bold=False,
    align="left",
    size=26,
):

    x1, y1, x2, y2 = bounds

    draw.rectangle(
        (x1, y1, x2, y2),
        fill=background,
        outline="#D1D5DB",
        width=1,
    )

    font = get_font(size, bold)

    available = x2 - x1 - 24

    while draw.textlength(text, font=font) > available:

        size -= 1

        if size < 14:
            raise ImageReportError(
                "Cell text exceeds available width."
            )

        font = get_font(size, bold)

    y = (y1 + y2) / 2

    if align == "right":

        draw.text(
            (x2 - 12, y),
            text,
            fill=foreground,
            font=font,
            anchor="rm",
        )

    elif align == "center":

        draw.text(
            ((x1 + x2) / 2, y),
            text,
            fill=foreground,
            font=font,
            anchor="mm",
        )

    else:

        draw.text(
            (x1 + 12, y),
            text,
            fill=foreground,
            font=font,
            anchor="lm",
        )


def render_report(rows, report, destination):

    height = (
        HEADER_HEIGHT
        + len(rows) * ROW_HEIGHT
        + FOOTER_HEIGHT
    )

    image = Image.new(
        "RGB",
        (WIDTH, height),
        "#FFFFFF",
    )

    draw = ImageDraw.Draw(image)

    metadata = report["metadata"]

    draw.rectangle(
        (0, 0, WIDTH, HEADER_HEIGHT - 15),
        fill="#14263D",
    )

    header_lines = [
        (
            "INFINITE BUSINESS VENTURES",
            38, True, "#FFFFFF"
        ),
        (
            f"Daily Revenue Update | {report['today_date']}",
            30, False, "#E2E8F0"
        ),
        (
            f"Generated: {metadata['generated_local']}",
            27, False, "#FFFFFF"
        ),
        (
            f"Latest sale: {metadata['latest_sale_local']}",
            27, False, "#CBD5E1"
        ),
        (
            f"Latest return date: {metadata['latest_return_date']}",
            27, False, "#CBD5E1"
        ),
        (
            "Sri Lanka Time (UTC+05:30)",
            24, False, "#CBD5E1"
        ),
    ]

    positions = [18, 67, 113, 151, 189, 227]

    for position, item in zip(positions, header_lines):

        text, size, bold, color = item

        draw.text(
            (MARGIN, position),
            text,
            font=get_font(size, bold),
            fill=color,
        )

    for index, row in enumerate(rows, start=1):

        y1 = HEADER_HEIGHT + (index - 1) * ROW_HEIGHT
        y2 = y1 + ROW_HEIGHT

        if index == 1:

            headers = [
                "Reporting Unit",
                "Today's Revenue",
                "Yesterday Revenue",
                "Delta",
            ]

            colors = [
                "#FFFF00",
                "#38761D",
                "#BF9000",
                "#B45F06",
            ]

            for col, label in enumerate(headers):

                draw_cell(
                    draw,
                    (
                        COLUMNS[col],
                        y1,
                        COLUMNS[col + 1],
                        y2,
                    ),
                    label,
                    colors[col],
                    foreground=(
                        "#111111"
                        if col == 0
                        else "#FFFFFF"
                    ),
                    bold=True,
                    align="center",
                )

            continue

        bold = index in [
            5, 12, 14, 15, 16, 21, 22, 23, 25
        ]

        dark = index in [22, 23, 25]

        color = row_color(index)

        draw_cell(
            draw,
            (COLUMNS[0], y1, COLUMNS[1], y2),
            row["label"],
            color,
            foreground="#FFFFFF" if dark else "#111111",
            bold=bold,
        )

        amounts = row["amounts"]

        if amounts is None:

            for col in range(1, 4):

                draw_cell(
                    draw,
                    (
                        COLUMNS[col],
                        y1,
                        COLUMNS[col + 1],
                        y2,
                    ),
                    "",
                    "#FFFFFF",
                )

            continue

        for col, cents in enumerate(amounts, start=1):

            background = (
                color
                if bold
                else [
                    "#FFF2CC",
                    "#D9EAD3",
                    "#F4CCCC",
                ][col - 1]
            )

            foreground = (
                "#FFFFFF"
                if dark
                else "#B00000"
                if cents < 0
                else "#111111"
            )

            draw_cell(
                draw,
                (
                    COLUMNS[col],
                    y1,
                    COLUMNS[col + 1],
                    y2,
                ),
                format_money(cents),
                background,
                foreground=foreground,
                bold=bold,
                align="right",
                size=28,
            )

    footer_y = HEADER_HEIGHT + len(rows) * ROW_HEIGHT + 12

    footer = [
        "DEVELOPMENT ONLY - NOT FOR DISTRIBUTION",
        (
            f"Snapshot {report['run_id']} | LKR | "
            f"Yesterday: {report['yesterday_date']}"
        ),
        "Available today vs full recorded yesterday",
        "Actual SOP export time: Not recorded",
        "Export completeness and approval pending",
    ]

    for index, line in enumerate(footer):

        draw.text(
            (MARGIN, footer_y + index * 36),
            line,
            font=get_font(25, index == 0),
            fill=(
                "#B91C1C"
                if index == 0
                else "#475569"
            ),
        )

    destination = Path(destination)

    destination.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    fd, name = tempfile.mkstemp(
        suffix=".png",
        dir=destination.parent,
    )

    os.close(fd)

    temp_path = Path(name)

    try:

        image.save(temp_path, format="PNG")

        with Image.open(temp_path) as check:

            if check.size != (WIDTH, height):

                raise ImageReportError(
                    "Unexpected image dimensions."
                )

            check.verify()

        os.replace(temp_path, destination)

    finally:

        image.close()

        if temp_path.exists():
            temp_path.unlink()

    return destination


def generate_image(run_id, report_date):

    config = load_excel_config()

    with closing(connect_database()) as conn:

        conn.execute("BEGIN")

        report = build_daily_comparison(
            conn,
            run_id,
            report_date,
        )

    if not report["reconciled"]:

        raise ImageReportError(
            "Financial reconciliation failed."
        )

    rows = build_rows(report, config)

    path = render_report(
        rows,
        report,
        OUTPUT_DIR / (
            f"daily_update_{report_date}_run_{run_id}.png"
        ),
    )

    with Image.open(path) as image:

        width, height = image.size

    print("\n=== AUTOMATED IMAGE REPORT ===")

    print("Snapshot ID:", run_id)
    print("Report date:", report_date)
    print("Financial cells: 54")
    print("Daily revenue reconciliation: PASSED")
    print("Subtotal reconciliation: PASSED")
    print("Image dimensions:", f"{width} x {height}")
    print("Image integrity: PASSED")
    print("Output:", path.name)
    print("File size:", path.stat().st_size, "bytes")
    print("Report status: DEVELOPMENT ONLY")

    print("\nIMAGE REPORT GENERATION: SUCCESSFUL")

    return path


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--run-id",
        type=int,
        required=True,
    )

    parser.add_argument(
        "--date",
        required=True,
    )

    args = parser.parse_args()

    generate_image(
        args.run_id,
        args.date,
    )
