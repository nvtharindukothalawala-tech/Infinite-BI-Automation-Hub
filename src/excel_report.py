"""Generate daily Excel management comparison reports."""

from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from decimal import Decimal
import argparse
import json
import os
import tempfile

from openpyxl import load_workbook
from openpyxl.workbook.properties import CalcProperties

from src.database import connect_database, file_hash
from src.daily_revenue import build_daily_comparison


ROOT = Path(__file__).resolve().parents[1]

TEMPLATE_PATH = (
    ROOT / "data/templates/daily_update_template.xlsx"
)

EXCEL_CONFIG_PATH = (
    ROOT / "config/excel_report.json"
)

OUTPUT_DIR = ROOT / "output/reports"


class ExcelReportError(ValueError):
    """Raised when Excel report validation fails."""


def load_excel_config(path=EXCEL_CONFIG_PATH):

    with Path(path).open(encoding="utf-8-sig") as file:
        config = json.load(file)

    if config["schema_version"] != 1:
        raise ExcelReportError("Invalid configuration version.")

    if set(config["entity_cells"]) & set(config["group_cells"]):
        raise ExcelReportError("Duplicate financial cells.")

    if not set(config["formula_cells"]).issubset(
        config["group_cells"]
    ):
        raise ExcelReportError("Invalid formula configuration.")

    if config["report_range"] != "A1:E25":
        raise ExcelReportError("Invalid report range.")

    return config


def build_cell_values(report, config):

    values = {}

    assignments = [
        (config["entity_cells"], report["entities"]),
        (config["group_cells"], report["groups"]),
    ]

    for cells, metrics in assignments:

        for cell, name in cells.items():

            if name not in metrics:
                raise ExcelReportError(
                    "Unknown reporting assignment."
                )

            row = int(cell[1:])
            item = metrics[name]

            for column, field in (
                config["comparison_columns"].items()
            ):
                values[f"{column}{row}"] = item[field]

            if values[f"C{row}"] - values[f"D{row}"] != (
                values[f"E{row}"]
            ):
                raise ExcelReportError(
                    f"Delta mismatch at row {row}."
                )

    return values


def build_formulas(config):

    formulas = {}

    for cell, formula in config["formula_cells"].items():

        formulas[cell] = formula

        row = int(cell[1:])

        formulas[f"D{row}"] = formula.replace("C", "D")

    report_cells = (
        set(config["entity_cells"])
        | set(config["group_cells"])
    )

    for cell in report_cells:

        row = int(cell[1:])

        formulas[f"E{row}"] = f"=C{row}-D{row}"

    return formulas


def validate_template(ws, config, formulas):

    for cell, formula in formulas.items():

        if ws[cell].value != formula:

            raise ExcelReportError(
                f"Original template formula mismatch: {cell}"
            )


def verify_formula_totals(values, config):

    # Independently evaluate the original subtotal structure.
    checks = {
        5: [2, 3, 4],
        12: [7, 8, 9, 10, 11],
        15: [12, 4],
        16: [2, 3],
        22: [5, 12],
        23: [17, 18, 19],
        25: [22, 23],
    }

    for column in ["C", "D", "E"]:

        for target, members in checks.items():

            expected = sum(
                values[f"{column}{row}"]
                for row in members
            )

            if values[f"{column}{target}"] != expected:

                raise ExcelReportError(
                    f"Subtotal mismatch: {column}{target}"
                )

    return True


def verify_output(
    path,
    config,
    values,
    formulas,
    preserve_formulas,
):

    wb = load_workbook(path, data_only=False)

    try:

        ws = wb[config["worksheet"]]

        for cell, cents in values.items():

            actual = ws[cell].value

            if preserve_formulas and cell in formulas:

                if actual != formulas[cell]:

                    raise ExcelReportError(
                        f"Formula mismatch: {cell}"
                    )

            else:

                if not isinstance(actual, (int, float)):

                    raise ExcelReportError(
                        f"Invalid amount: {cell}"
                    )

                expected = Decimal(cents) / Decimal(100)

                if Decimal(str(actual)) != expected:

                    raise ExcelReportError(
                        f"Amount mismatch: {cell}"
                    )

        if "A1:E25" not in str(ws.print_area).replace("$", ""):

            raise ExcelReportError("Incorrect print area.")

        if "TEST" not in str(ws["B1"].value):

            raise ExcelReportError(
                "Missing development report label."
            )

    finally:

        wb.close()

    return True


def write_excel_report(
    template_path,
    destination,
    config,
    values,
    report,
    preserve_formulas=True,
):

    template_path = Path(template_path)
    destination = Path(destination)

    if template_path.resolve() == destination.resolve():

        raise ExcelReportError(
            "Cannot overwrite original template."
        )

    original_hash = file_hash(template_path)

    formulas = build_formulas(config)

    verify_formula_totals(values, config)

    destination.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    fd, temp_name = tempfile.mkstemp(
        suffix=".xlsx",
        dir=destination.parent,
    )

    os.close(fd)

    temp_path = Path(temp_name)

    try:

        wb = load_workbook(
            template_path,
            data_only=False,
        )

        try:

            ws = wb[config["worksheet"]]

            validate_template(ws, config, formulas)

            for cell, cents in values.items():

                if preserve_formulas and cell in formulas:

                    ws[cell] = formulas[cell]

                else:

                    ws[cell] = float(
                        Decimal(cents) / Decimal(100)
                    )

                ws[cell].number_format = (
                    '#,##0.00;[Red]-#,##0.00;0.00'
                )

            timestamp = report["metadata"]

            generated_time = (
                timestamp["generated_local"].split(" ", 1)[1]
            )

            ws[config["timestamp_cell"]] = (
                f"TEST {report['today_date']} | {generated_time}"
            )

            ws["C1"] = "Today's Revenue"
            ws["D1"] = "Yesterday Revenue"
            ws["E1"] = "Delta"

            for column, width in (
                config["column_widths"].items()
            ):

                ws.column_dimensions[column].width = width

            # Remove obsolete helper data from the copy.
            for row in ws.iter_rows(
                min_row=1,
                max_row=ws.max_row,
                min_col=7,
                max_col=19,
            ):

                for cell in row:
                    cell.value = None

            ws.column_dimensions["B"].width = max(
                ws.column_dimensions["B"].width, 42
            )

            ws.print_area = config["report_range"]

            wb.calculation = CalcProperties(
                calcMode="auto",
                fullCalcOnLoad=True,
                forceFullCalc=True,
            )

            if "Report_Metadata" in wb.sheetnames:

                del wb["Report_Metadata"]

            metadata = wb.create_sheet("Report_Metadata")

            metadata.append(["Field", "Value"])

            entries = {
                "Snapshot ID": report["run_id"],
                "Today": report["today_date"],
                "Yesterday": report["yesterday_date"],
                "Report status": "DEVELOPMENT ONLY",
                "Revenue basis": (
                    "Sales Amount minus Sale Amount"
                ),
                "Comparison mode": report["comparison_mode"],
                "Generated local": timestamp["generated_local"],
                "Generated UTC": timestamp["generated_utc"],
                "Timezone": timestamp["timezone"],
                "Latest recorded sale": (
                    timestamp["latest_sale_local"]
                ),
                "Latest recorded return date": (
                    timestamp["latest_return_date"]
                ),
                "Snapshot imported": (
                    timestamp["snapshot_loaded_local"]
                ),
                "SOP export captured at": (
                    timestamp["export_captured_at"]
                    or "Not recorded"
                ),
                "Export completeness": "NOT VERIFIED",
                "Business approval": report["approval_status"],
            }

            for key, value in entries.items():

                metadata.append([key, value])

            metadata.column_dimensions["A"].width = 32
            metadata.column_dimensions["B"].width = 65

            wb.save(temp_path)

        finally:

            wb.close()

        verify_output(
            temp_path,
            config,
            values,
            formulas,
            preserve_formulas,
        )

        if file_hash(template_path) != original_hash:

            raise ExcelReportError(
                "Original template changed."
            )

        os.replace(temp_path, destination)

    finally:

        if temp_path.exists():
            temp_path.unlink()

    return destination


def generate_reports(run_id, report_date):

    config = load_excel_config()

    with closing(connect_database()) as conn:

        conn.execute("BEGIN")

        report = build_daily_comparison(
            conn,
            run_id,
            report_date,
        )


    if not report["reconciled"]:

        raise ExcelReportError(
            "Report reconciliation failed."
        )

    values = build_cell_values(report, config)

    verify_formula_totals(values, config)

    prefix = (
        f"daily_update_{report_date}_run_{run_id}"
    )

    formula_report = write_excel_report(
        TEMPLATE_PATH,
        OUTPUT_DIR / f"{prefix}.xlsx",
        config,
        values,
        report,
        preserve_formulas=True,
    )

    values_report = write_excel_report(
        TEMPLATE_PATH,
        OUTPUT_DIR / f"{prefix}_values.xlsx",
        config,
        values,
        report,
        preserve_formulas=False,
    )

    print("\n=== CORRECTED DAILY EXCEL REPORT ===")

    print("Snapshot ID:", run_id)
    print("Today:", report["today_date"])
    print("Yesterday:", report["yesterday_date"])

    print("Financial cells:", len(values))
    print("Preserved formulas:", len(build_formulas(config)))

    print("Today's revenue: PASSED")
    print("Yesterday's revenue: PASSED")
    print("Delta reconciliation: PASSED")
    print("Subtotal reconciliation: PASSED")
    print("Template integrity: PRESERVED")

    print("Print area: A1:E25")

    print("Formula report:", formula_report.name)
    print("Values report:", values_report.name)

    print("Report status: DEVELOPMENT ONLY")

    print("\nDAILY EXCEL GENERATION: SUCCESSFUL")


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--run-id",
        required=True,
        type=int,
    )

    parser.add_argument(
        "--date",
        required=True,
    )

    args = parser.parse_args()

    generate_reports(
        args.run_id,
        args.date,
    )
