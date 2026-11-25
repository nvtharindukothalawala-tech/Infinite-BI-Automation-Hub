"""Google Sheets integration for daily management reporting."""

import argparse
import os
import re
from datetime import datetime
from src.report_metadata import LOCAL_TIMEZONE

import google.auth
from googleapiclient.discovery import build

from src.excel_report import (
    load_excel_config,
    build_cell_values,
    verify_formula_totals,
)


SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets"
]

TEST_TITLE = "Infinite BI - Daily Update TEST"
WORKSHEET = "Daily_Update"
REPORT_RANGE = "Daily_Update!A1:E25"


class GoogleSheetsError(ValueError):
    """Raised when spreadsheet validation fails."""


def get_service():

    credentials, _ = google.auth.default(
        scopes=SCOPES
    )

    return build(
        "sheets",
        "v4",
        credentials=credentials,
        cache_discovery=False,
    )


def get_spreadsheet_id(url):

    match = re.search(
        r"^https://docs\.google\.com/spreadsheets/d/"
        r"([A-Za-z0-9_-]+)(?:/|$)",
        url.strip(),
    )

    if not match:
        raise GoogleSheetsError(
            "Invalid Google Sheets URL."
        )

    return match.group(1)


def validate_target(service, spreadsheet_id):

    metadata = service.spreadsheets().get(
        spreadsheetId=spreadsheet_id,
        fields="properties(title),"
               "sheets(properties(sheetId,title))",
    ).execute()

    if metadata["properties"]["title"] != TEST_TITLE:

        raise GoogleSheetsError(
            "Only the designated TEST spreadsheet is allowed."
        )

    for sheet in metadata["sheets"]:

        properties = sheet["properties"]

        if properties["title"] == WORKSHEET:

            return properties["sheetId"]

    raise GoogleSheetsError(
        "Daily_Update worksheet not found."
    )


def build_report_rows(report, config, labels, heading):

    values = build_cell_values(
        report,
        config,
    )

    verify_formula_totals(values, config)

    rows = [[""] * 5 for _ in range(25)]

    rows[0] = [
        "",
        heading,
        "Today's Revenue",
        "Yesterday Revenue",
        "Delta",
    ]

    rows[13][1] = "TOTAL BY BRAND:"
    rows[20][1] = "SECTOR:"

    financial_cells = (
        set(config["entity_cells"])
        | set(config["group_cells"])
    )

    for cell in financial_cells:

        row = int(cell[1:])

        rows[row - 1][0] = (
            "F"
            if cell in config["formula_cells"]
            else "M"
        )

        rows[row - 1][1] = labels[row]

        for index, column in enumerate(
            ["C", "D", "E"],
            start=2,
        ):

            rows[row - 1][index] = (
                values[f"{column}{row}"] / 100
            )

    return rows


def rgb(hex_color):

    value = hex_color.lstrip("#")

    return {
        "red": int(value[0:2], 16) / 255,
        "green": int(value[2:4], 16) / 255,
        "blue": int(value[4:6], 16) / 255,
    }


def build_format_requests(sheet_id):

    requests = []

    def paint(r1, r2, c1, c2, color,
              bold=False, white=False):

        requests.append({
            "repeatCell": {
                "range": {
                    "sheetId": sheet_id,
                    "startRowIndex": r1 - 1,
                    "endRowIndex": r2,
                    "startColumnIndex": c1 - 1,
                    "endColumnIndex": c2,
                },
                "cell": {
                    "userEnteredFormat": {
                        "backgroundColor": rgb(color),
                        "textFormat": {
                            "fontFamily": "Arial",
                            "fontSize": 10,
                            "bold": bold,
                            "foregroundColor": rgb(
                                "FFFFFF" if white else "000000"
                            ),
                        },
                        "verticalAlignment": "MIDDLE",
                    }
                },
                "fields": (
                    "userEnteredFormat.backgroundColor,"
                    "userEnteredFormat.textFormat,"
                    "userEnteredFormat.verticalAlignment"
                ),
            }
        })

    # Reset the designated report area.
    paint(1, 25, 1, 5, "FFFFFF")

    # Header formatting.
    paint(1, 1, 2, 2, "FFFF00", True)
    paint(1, 1, 3, 3, "38761D", True, True)
    paint(1, 1, 4, 4, "BF9000", True, True)
    paint(1, 1, 5, 5, "B45F06", True, True)

    # Main financial columns.
    paint(2, 25, 3, 3, "FFF2CC")
    paint(2, 25, 4, 4, "D9EAD3")
    paint(2, 25, 5, 5, "F4CCCC")

    # Brand row colors.
    colors = {
        2: "D9D9D9",
        3: "D9E5F1",
        4: "FFE699",
        7: "F9CB9C",
        8: "CFE2F3",
        9: "EAD1DC",
        10: "FFF2CC",
        11: "D9EAD3",
        17: "C9DAF8",
        18: "F4CCCC",
        19: "FFE599",
    }

    for row, color in colors.items():
        paint(row, row, 2, 2, color)

    # Subtotals.
    for row in [5, 12]:
        paint(row, row, 2, 5, "FFFF00", True)

    for row in [15, 16]:
        paint(row, row, 2, 5, "D9D9D9", True)

    # Sector totals and grand total.
    paint(22, 22, 2, 5, "A64D79", True, True)
    paint(23, 23, 2, 5, "666666", True, True)
    paint(25, 25, 2, 5, "3C78D8", True, True)

    # Blank separator rows.
    for row in [6, 13, 14, 20, 21, 24]:
        paint(row, row, 2, 5, "FFFFFF", row in [14, 21])

    # Financial number formatting.
    requests.append({
        "repeatCell": {
            "range": {
                "sheetId": sheet_id,
                "startRowIndex": 1,
                "endRowIndex": 25,
                "startColumnIndex": 2,
                "endColumnIndex": 5,
            },
            "cell": {
                "userEnteredFormat": {
                    "numberFormat": {
                        "type": "NUMBER",
                        "pattern": "#,##0.00;[Red]-#,##0.00",
                    },
                    "horizontalAlignment": "RIGHT",
                }
            },
            "fields": (
                "userEnteredFormat.numberFormat,"
                "userEnteredFormat.horizontalAlignment"
            ),
        }
    })

    # Column widths in pixels.
    for column, width in enumerate(
        [35, 340, 155, 155, 155]
    ):

        requests.append({
            "updateDimensionProperties": {
                "range": {
                    "sheetId": sheet_id,
                    "dimension": "COLUMNS",
                    "startIndex": column,
                    "endIndex": column + 1,
                },
                "properties": {
                    "pixelSize": width,
                },
                "fields": "pixelSize",
            }
        })

    return requests


def demo_report(config):

    # Entirely fictional financial values in cents.
    checks = {
        5: [2, 3, 4],
        12: [7, 8, 9, 10, 11],
        15: [12, 4],
        16: [2, 3],
        22: [5, 12],
        23: [17, 18, 19],
        25: [22, 23],
    }

    base_rows = [
        2, 3, 4, 7, 8, 9,
        10, 11, 17, 18, 19,
    ]

    data = {}

    for index, row in enumerate(base_rows, start=1):

        today = index * 125000

        yesterday = index * (
            150000 if index % 2 == 0 else 100000
        )

        data[row] = {
            "today_cents": today,
            "yesterday_cents": yesterday,
            "delta_cents": today - yesterday,
        }

    for target, members in checks.items():

        data[target] = {
            key: sum(data[row][key] for row in members)
            for key in [
                "today_cents",
                "yesterday_cents",
                "delta_cents",
            ]
        }

    report = {
        "entities": {
            name: data[int(cell[1:])]
            for cell, name in
            config["entity_cells"].items()
        },
        "groups": {
            name: data[int(cell[1:])]
            for cell, name in
            config["group_cells"].items()
        },
    }

    labels = {
        row: f"Test Outlet {index}"
        for index, row in enumerate(base_rows, start=1)
    }

    labels.update({
        5: "MENS FASHION TOTAL",
        12: "WOMENS & KIDS FASHION TOTAL",
        15: "TEST BRAND GROUP A",
        16: "TEST BRAND GROUP B",
        17: "TEST COMBINED OUTLETS",
        22: "FASHION",
        23: "NON FASHION",
        25: "GRAND TOTAL",
    })

    return report, labels


def normalize_rows(rows):

    result = []

    for index in range(25):

        row = list(rows[index]) if index < len(rows) else []

        if len(row) > 5:
            raise GoogleSheetsError(
                "Unexpected report width."
            )

        result.append(row + [""] * (5 - len(row)))

    return result


def publish_demo():

    url = os.environ.get(
        "INFINITE_TEST_SHEET_URL",
        "",
    )

    spreadsheet_id = get_spreadsheet_id(url)

    config = load_excel_config()

    report, labels = demo_report(config)

    rows = build_report_rows(
        report,
        config,
        labels,
        "TEST | " + datetime.now(
            LOCAL_TIMEZONE
        ).strftime("%Y-%m-%d %I:%M:%S %p"),
    )

    service = get_service()

    sheet_id = validate_target(
        service,
        spreadsheet_id,
    )

    service.spreadsheets().values().update(
        spreadsheetId=spreadsheet_id,
        range=REPORT_RANGE,
        valueInputOption="RAW",
        body={"values": rows},
    ).execute()

    requests = build_format_requests(sheet_id)

    service.spreadsheets().batchUpdate(
        spreadsheetId=spreadsheet_id,
        body={"requests": requests},
    ).execute()

    actual = service.spreadsheets().values().get(
        spreadsheetId=spreadsheet_id,
        range=REPORT_RANGE,
        valueRenderOption="UNFORMATTED_VALUE",
    ).execute().get("values", [])

    if normalize_rows(actual) != normalize_rows(rows):

        raise GoogleSheetsError(
            "Read-back reconciliation failed."
        )

    print("\n=== GOOGLE SHEETS REPORT ===")
    print("Target spreadsheet: VERIFIED")
    print("Report range: A1:E25")
    print("Financial cells: 54")
    print("Report structure: PASSED")
    print("Formatting requests: APPLIED")
    print("Daily comparison: PASSED")
    print("Subtotal reconciliation: PASSED")
    print("Read-back validation: PASSED")
    print("Data type: FICTIONAL TEST DATA")
    print("Report status: DEVELOPMENT ONLY")
    print("\nGOOGLE SHEETS REPORT: SUCCESSFUL")


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--demo",
        action="store_true",
        required=True,
    )

    parser.parse_args()

    publish_demo()
