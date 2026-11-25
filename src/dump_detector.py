"""Detect incoming SOP sales and returns workbooks."""

import argparse
import time

from pathlib import Path
from zipfile import is_zipfile

from openpyxl import load_workbook

from src.ingestion import (
    SALES_COLUMNS,
    RETURNS_COLUMNS,
    EXCLUDED_SALES_COLUMNS,
)


ROOT = Path(__file__).resolve().parents[1]

INCOMING_DIR = ROOT / "data/incoming"


class DumpDetectionError(ValueError):
    """Raised when incoming dumps cannot be identified."""


def is_stable_file(path, wait_seconds=2):

    path = Path(path)

    if not path.is_file():
        return False

    before = path.stat()

    if before.st_size == 0:
        return False

    time.sleep(wait_seconds)

    try:
        after = path.stat()

    except FileNotFoundError:
        return False

    return (
        before.st_size == after.st_size
        and before.st_mtime_ns == after.st_mtime_ns
    )


def read_headers(path):

    path = Path(path)

    if not is_zipfile(path):

        raise DumpDetectionError(
            "Invalid or incomplete Excel workbook."
        )

    wb = load_workbook(
        path,
        read_only=True,
        data_only=True,
    )

    try:

        if "Report" not in wb.sheetnames:

            raise DumpDetectionError(
                "Report worksheet not found."
            )

        ws = wb["Report"]

        ws.reset_dimensions()

        row = next(
            ws.iter_rows(values_only=True),
            (),
        )

        headers = [
            str(value).strip()
            if value is not None
            else ""
            for value in row
        ]

        if not headers or "" in headers:

            raise DumpDetectionError(
                "Missing column headers."
            )

        if len(headers) != len(set(headers)):

            raise DumpDetectionError(
                "Duplicate column headers."
            )

        return headers

    finally:

        wb.close()


def detect_dump_type(headers):

    actual = set(headers)

    sales = set(SALES_COLUMNS)

    returns = set(RETURNS_COLUMNS)

    allowed_sales = (
        sales | set(EXCLUDED_SALES_COLUMNS)
    )

    if (
        sales.issubset(actual)
        and actual.issubset(allowed_sales)
    ):

        return "sales"

    if actual == returns:

        return "returns"

    raise DumpDetectionError(
        "Unrecognized SOP column structure."
    )


def scan_incoming(
    directory=INCOMING_DIR,
    wait_seconds=2,
):

    directory = Path(directory)

    directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    result = {
        "sales": [],
        "returns": [],
        "invalid": [],
        "unstable": [],
    }

    for path in sorted(directory.iterdir()):

        if not path.is_file():
            continue

        if path.name.startswith("~$"):
            continue

        if path.suffix.lower() != ".xlsx":
            continue

        try:

            if not is_stable_file(
                path,
                wait_seconds,
            ):

                result["unstable"].append(path)

                continue

            headers = read_headers(path)

            dump_type = detect_dump_type(
                headers
            )

            result[dump_type].append(path)

        except Exception as error:

            result["invalid"].append({
                "path": path,
                "reason": type(error).__name__
                + ": " + str(error),
            })

    return result


def select_dump_pair(result):

    if result["unstable"]:

        raise DumpDetectionError(
            "Some files are still changing."
        )

    if result["invalid"]:

        raise DumpDetectionError(
            "Invalid workbooks require review."
        )

    sales = result["sales"]

    returns = result["returns"]

    if len(sales) != 1:

        raise DumpDetectionError(
            f"Expected one sales dump; found {len(sales)}."
        )

    if len(returns) != 1:

        raise DumpDetectionError(
            f"Expected one returns dump; found {len(returns)}."
        )

    return sales[0], returns[0]


def main():

    parser = argparse.ArgumentParser(
        description="Detect incoming SOP workbooks."
    )

    parser.add_argument(
        "--directory",
        type=Path,
        default=INCOMING_DIR,
    )

    args = parser.parse_args()

    result = scan_incoming(args.directory)

    print("\n=== AUTOMATIC DUMP DETECTION ===")

    print("Sales files:", len(result["sales"]))
    print("Returns files:", len(result["returns"]))
    print("Invalid files:", len(result["invalid"]))
    print("Unstable files:", len(result["unstable"]))

    for kind in ["sales", "returns"]:

        for path in result[kind]:

            print(f"{kind.upper()}: {path.name}")

    for item in result["invalid"]:

        print(
            "INVALID:",
            item["path"].name,
            "|",
            item["reason"],
        )

    try:

        sales, returns = select_dump_pair(
            result
        )

    except DumpDetectionError as error:

        print("Processing status: WAITING")
        print("Reason:", error)

        return 1

    print("Sales identification: PASSED")
    print("Returns identification: PASSED")
    print("File pair validation: PASSED")
    print("Processing status: READY")

    print("\nDUMP DETECTION: SUCCESSFUL")

    return 0


if __name__ == "__main__":

    raise SystemExit(main())
