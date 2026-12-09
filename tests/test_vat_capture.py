"""Stage 1: capture VAT without changing legacy reporting or snapshots."""
from contextlib import closing
import sqlite3
import pandas as pd
import pytest
from openpyxl import Workbook
from src.ingestion import SALES_COLUMNS, EXCLUDED_SALES_COLUMNS, load_sales, load_sales_with_vat, SchemaValidationError
from src.cleaning import clean_sales, DataQualityError
from src.database import initialize_database, connect_database, insert_sales, reconcile_database, DatabaseError
from test_database import create_run, sales, returns
from src.database import insert_returns


def export(path, fields, values):
    wb = Workbook()
    ws = wb.active
    ws.title = "Report"
    ws.append(SALES_COLUMNS + fields)
    row = dict.fromkeys(SALES_COLUMNS, 0)
    row.update({"Bill No": "001", "Location": "Test Outlet", "Product": "Item", "Date": "2026-12-09", "Sales Amount": 100})
    ws.append([row[c] for c in SALES_COLUMNS] + values)
    ws.append(["Grand Total"] + [None] * (len(SALES_COLUMNS) - 1 + len(fields)))
    wb.save(path)
    wb.close()
    return path


def test_preserve_vat_and_summary_removal(tmp_path):
    path = export(tmp_path / "sales.xlsx", EXCLUDED_SALES_COLUMNS, [18, 118])
    legacy = load_sales(path)
    enriched = clean_sales(load_sales_with_vat(path))
    assert len(legacy) == len(enriched) == 1
    assert "VAT Amount" not in legacy
    assert enriched["VAT Amount"].iloc[0] == 18
    assert enriched["Total (incl. VAT)"].iloc[0] == 118


def test_legacy_source_still_valid(tmp_path):
    path = export(tmp_path / "sales.xlsx", [], [])
    assert "VAT Amount" not in clean_sales(load_sales_with_vat(path))


def test_partial_fields_rejected(tmp_path):
    path = export(tmp_path / "sales.xlsx", ["VAT Amount"], [18])
    with pytest.raises(SchemaValidationError):
        load_sales_with_vat(path)


def test_incorrect_inclusive_total_rejected(tmp_path):
    path = export(tmp_path / "sales.xlsx", EXCLUDED_SALES_COLUMNS, [18, 119])
    with pytest.raises(DataQualityError):
        clean_sales(load_sales_with_vat(path))


def test_blank_vat_rejected(tmp_path):
    path = export(tmp_path / "sales.xlsx", EXCLUDED_SALES_COLUMNS, [None, 118])
    with pytest.raises(DataQualityError):
        clean_sales(load_sales_with_vat(path))


def test_vat_storage_reconciliation_and_legacy_isolation(tmp_path, sales, returns):
    with closing(connect_database(tmp_path / "vat.db")) as con:
        initialize_database(con)
        old_run = create_run(con)
        insert_sales(con, old_run, sales)
        insert_returns(con, old_run, returns)
        enriched = sales.assign(**{"VAT Amount": [0, 20], "Total (incl. VAT)": [1000.25, 2020.50]})
        new_run = create_run(con, token="d")
        insert_sales(con, new_run, enriched)
        insert_returns(con, new_run, returns)
        assert reconcile_database(con, new_run, enriched, returns)
        assert reconcile_database(con, old_run, enriched, returns, allow_legacy_vat=True)
        with pytest.raises(DatabaseError):
            reconcile_database(con, old_run, enriched, returns)
        assert con.execute("SELECT vat_amount_cents, sales_including_vat_cents FROM fact_sales WHERE run_id=? ORDER BY source_line_no", (old_run,)).fetchall() == [(None, None), (None, None)]
        assert con.execute("SELECT SUM(vat_amount_cents), SUM(sales_including_vat_cents) FROM fact_sales WHERE run_id=?", (new_run,)).fetchone() == (2000, 302075)
        con.execute("UPDATE fact_sales SET vat_amount_cents=999 WHERE run_id=? AND source_line_no=1", (new_run,))
        with pytest.raises(DatabaseError):
            reconcile_database(con, new_run, enriched, returns)


def test_legacy_schema_migration(tmp_path):
    with closing(connect_database(tmp_path / "legacy.db")) as con:
        # Simulate the old schema by creating the current schema, then removing the new fields.
        initialize_database(con)
        con.execute("ALTER TABLE fact_sales DROP COLUMN vat_amount_cents")
        con.execute("ALTER TABLE fact_sales DROP COLUMN sales_including_vat_cents")
        con.commit()
        initialize_database(con)
        initialize_database(con)
        cols = {row[1] for row in con.execute("PRAGMA table_info(fact_sales)")}
        assert {"vat_amount_cents", "sales_including_vat_cents"} <= cols
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
