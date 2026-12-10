import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook
from PIL import Image

from src.database import load_database, connect_database
from src.ingestion import SALES_COLUMNS, RETURNS_COLUMNS
from src.mapping import CONFIG_PATH
from src import financial_review_integration as review
from src.import_validation import validate_import

DAY = "2026-12-09"


def workbook(path, headers, rows):
    wb = Workbook(); ws = wb.active; ws.title = "Report"; ws.append(headers)
    for row in rows:
        ws.append([row.get(k) for k in headers])
    wb.save(path); wb.close()


@pytest.fixture
def sources(tmp_path):
    location = "be dapper shop - be dapper shop"
    base = {"Bill No":"B1", "Location":location, "Product":"A", "Date":DAY+" 10:00:00",
            "Delivery Amount":0, "Cost Price":50, "Sales Price":100, "Discount":0,
            "Sold Qty":1, "Cost Amount":50, "Sales Amount":100,
            "VAT Amount":18, "Total (incl. VAT)":118}
    sales = tmp_path / "sales.xlsx"; returns = tmp_path / "returns.xlsx"
    workbook(sales, SALES_COLUMNS + ["VAT Amount", "Total (incl. VAT)"],
             [base, dict(base, Product="B"), {**base, "Date":"2026-12-08 10:00:00"}])
    workbook(returns, RETURNS_COLUMNS, [])
    return sales, returns, CONFIG_PATH


def test_opt_in(monkeypatch):
    monkeypatch.delenv("INFINITE_FINANCIAL_REVIEW_ENABLED", raising=False)
    assert not review.review_enabled()
    monkeypatch.setenv("INFINITE_FINANCIAL_REVIEW_ENABLED", "true")
    assert review.review_enabled()


def test_validate_excludes_vat(sources, monkeypatch):
    monkeypatch.setenv("INFINITE_FINANCIAL_REVIEW_ENABLED", "true")
    r = validate_import(*sources[:2], DAY, mapping_path=sources[2])
    assert r["status"] == "VALIDATED" and r["financial_reconciliation"]
    assert set(r["excluded_sales_columns"]) == {"VAT Amount", "Total (incl. VAT)"} and review.REVIEW_NOTICE in r["warnings"]


def test_missing_vat_allows_review(sources, monkeypatch):
    monkeypatch.setenv("INFINITE_FINANCIAL_REVIEW_ENABLED", "true")
    path = sources[0]; wb = load_workbook(path); ws = wb["Report"]; ws.delete_cols(len(SALES_COLUMNS)+1, 2); wb.save(path); wb.close()
    r = validate_import(*sources[:2], DAY, mapping_path=sources[2])
    assert r["status"] == "VALIDATED" and r["financial_reconciliation"]
    assert not review.require_sales_source(path).empty
    monkeypatch.delenv("INFINITE_FINANCIAL_REVIEW_ENABLED")
    assert validate_import(*sources[:2], DAY, mapping_path=sources[2])["status"] == "VALIDATED"


@pytest.mark.parametrize("legacy", [False, True])
def test_exact_snapshot_and_archived_outputs(tmp_path, sources, legacy):
    db = tmp_path / "original.db"
    run = load_database(database_path=db, sales_path=sources[0], returns_path=sources[1], mapping_path=sources[2])["run_id"]
    with closing(connect_database(db)) as c:
        if legacy:
            c.execute("UPDATE fact_sales SET vat_amount_cents=NULL, sales_including_vat_cents=NULL WHERE run_id=?", (run,)); c.commit()
        original = list(c.execute("SELECT * FROM fact_sales"))
    out = tmp_path / "reports"; out.mkdir()
    with closing(sqlite3.connect(db.resolve().as_uri()+"?mode=ro", uri=True)) as c:
        c.execute("BEGIN")
        paths = review.generate_batch_review(c, run, DAY, sources, out)
    stem = f"daily_update_{DAY}_run_{run}"
    assert [p.name for p in paths] == [stem+".xlsx",stem+"_values.xlsx",stem+".png"]
    wb = load_workbook(paths[1]); ws=wb["Sheet1"]
    assert [ws[f"{col}25"].value for col in "CDEFG"] == [200,1,200,100,100]
    assert ws["B26"].value == "REVIEW ONLY - NOT FOR DISTRIBUTION"; wb.close()
    with Image.open(paths[2]) as im: im.verify()
    with closing(connect_database(db)) as c:
        assert list(c.execute("SELECT * FROM fact_sales")) == original
        assert c.execute("SELECT COUNT(*) FROM pipeline_runs").fetchone()[0] == 1


def test_reject_changed_source(tmp_path, sources):
    db=tmp_path/"original.db"; run=load_database(database_path=db,sales_path=sources[0],returns_path=sources[1],mapping_path=sources[2])["run_id"]
    sources[0].write_bytes(sources[0].read_bytes()+b"changed")
    with closing(connect_database(db)) as c:
        with pytest.raises(ValueError,match="fingerprints"):
            review.verify_replay(c,run,DAY,sources)


"""Local workflow checks: use a temporary database/archive and mocked delivery service."""
from contextlib import closing
from dataclasses import dataclass
from datetime import date
import json
from pathlib import Path

import pytest
from fastapi import HTTPException
from openpyxl import load_workbook

from src.database import connect_database, initialize_database, load_database, file_hash


def test_review_batch_archive_and_downloads(tmp_path, sources, monkeypatch):
    from src.batch_ready import confirm_batch
    from src import batch_processor as batch
    from backend.app.services import reports as report_service
    monkeypatch.setenv("INFINITE_FINANCIAL_REVIEW_ENABLED", "true")
    db = tmp_path / "local-test.db"
    with closing(connect_database(db)) as c:
        initialize_database(c)
    monkeypatch.setattr(batch, "connect_database", lambda: connect_database(db))
    monkeypatch.setattr(batch, "load_database", lambda **kw: load_database(database_path=db, **kw))
    from src.dump_detector import scan_incoming
    monkeypatch.setattr(batch, "scan_incoming", lambda directory: scan_incoming(directory, wait_seconds=0))
    incoming = tmp_path / "incoming"; incoming.mkdir()
    for path in sources[:2]:
        (incoming / path.name).write_bytes(path.read_bytes())
    # Check the genuine confirmed batch path. No live database, archive or service.
    confirm_batch(directory=incoming, report_date=DAY)
    archive = tmp_path / "archive"
    manifest = batch.process_batch(DAY, incoming_dir=incoming, archive_dir=archive, keep_incoming=True, require_confirmation=True)
    assert manifest["status"] == "COMPLETED"
    assert manifest["financial_review_only"] is True
    assert len(manifest["reports"]) == 3
    batch_dir = archive / DAY / manifest["batch_id"]
    manifest_path = batch_dir / "manifest.json"
    assert json.loads(manifest_path.read_text(encoding="utf-8"))["financial_review_only"] is True
    for entry in manifest["reports"]:
        assert file_hash(batch_dir / entry["archived_path"]) == entry["sha256"]
    monkeypatch.setattr(report_service, "select_latest_manifest", lambda day: (manifest_path, manifest))
    for variant in ("formula", "values", "image"):
        f = report_service.get_report_file(date.fromisoformat(DAY), variant, manifest["batch_id"])
        assert f["content"] and f["batch_id"] == manifest["batch_id"]
    values = batch_dir / "reports" / f"daily_update_{DAY}_run_{manifest['run_id']}_values.xlsx"
    wb = load_workbook(values)
    assert [wb['Sheet1'][f'{col}25'].value for col in 'CDEFG'] == [200,1,200,100,100]
    wb.close()


def request():
    from backend.app.routers import whatsapp
    return whatsapp.ReportDeliveryRequest(report_date=date.fromisoformat(DAY), batch_id="review-test", group_id="synthetic@g.us", caption="Review test", approved=True, source_confirmed=True)


def test_mode_blocks_direct_delivery(monkeypatch):
    from backend.app.routers import whatsapp
    monkeypatch.setenv("INFINITE_FINANCIAL_REVIEW_ENABLED", "true")
    monkeypatch.setattr(whatsapp, "dispatch_whatsapp_report", lambda **kw: pytest.fail("Unexpected live send"))
    with pytest.raises(HTTPException) as exc:
        whatsapp.report_delivery(request())
    assert exc.value.status_code == 403
    assert "financial review" in exc.value.detail.lower()


def test_archived_review_blocked_after_restart(monkeypatch):
    from backend.app.routers import whatsapp
    monkeypatch.delenv("INFINITE_FINANCIAL_REVIEW_ENABLED", raising=False)
    for key in ("INFINITE_TRUSTED_WORKSTATION_MODE", "INFINITE_LOCAL_REPORTING_ENABLED", "WHATSAPP_REPORT_SEND_ENABLED", "WHATSAPP_GATEWAY_ENABLED", "WHATSAPP_DEV_SEND_ENABLED"):
        monkeypatch.setenv(key, "true")
    @dataclass
    class FakeConfig:
        allowed_group_ids: tuple = ()
        max_retries: int = 0
        timeout_seconds: float = 25.0
    monkeypatch.setattr(whatsapp.WhatsAppGatewayConfig, "from_env", lambda: FakeConfig())
    monkeypatch.setattr(whatsapp, "approved_report_groups", lambda: {"synthetic@g.us"})
    monkeypatch.setattr(whatsapp, "whatsapp_groups", lambda: {"groups":[{"id":"synthetic@g.us","name":"Fictional"}]})
    monkeypatch.setattr(whatsapp, "check_service_health", lambda config: {"service":{"status":"ready","sendingEnabled":True}})
    monkeypatch.setattr(whatsapp, "get_report_context", lambda day: (None, {"status":"COMPLETED", "financial_review_only":True}, {"batch_id":"review-test"}))
    monkeypatch.setattr(whatsapp, "dispatch_whatsapp_report", lambda **kw: pytest.fail("Unexpected live send"))
    with pytest.raises(HTTPException) as exc:
        whatsapp.report_delivery(request())
    assert exc.value.status_code == 403
    assert "not approved" in exc.value.detail.lower()


def test_approved_financial_report_generation(
    tmp_path, sources, monkeypatch
):

    monkeypatch.setenv(
        "INFINITE_FINANCIAL_REVIEW_ENABLED", "true"
    )
    monkeypatch.setenv(
        "INFINITE_FINANCIAL_DISTRIBUTION_ENABLED", "true"
    )

    db = tmp_path / "approved.db"

    run = load_database(
        database_path=db,
        sales_path=sources[0],
        returns_path=sources[1],
        mapping_path=sources[2],
    )["run_id"]

    out = tmp_path / "approved-reports"
    out.mkdir()

    with closing(connect_database(db)) as conn:

        conn.execute("PRAGMA query_only = ON")
        conn.execute("BEGIN")

        paths = review.generate_batch_review(
            conn,
            run,
            DAY,
            sources,
            out,
            approved=True,
        )

    assert len(paths) == 3

    with Image.open(paths[2]) as im:
        assert im.width == 1970
        im.verify()

    wb = load_workbook(paths[1])

    try:

        ws = wb["Sheet1"]

        assert [
            ws[f"{col}25"].value
            for col in "CDEFG"
        ] == [200, 1, 200, 100, 100]

        assert ws["B26"].value == (
            "INTERNAL DAILY FINANCIAL REPORT"
        )

        metadata = {
            row[0]: row[1]
            for row in wb["Review_Metadata"].values
            if row[0] is not None
        }

        assert metadata["Business approval"] == (
            "DISTRIBUTION APPROVED"
        )

        assert metadata["Source completeness"] == (
            "NOT VERIFIED"
        )

    finally:
        wb.close()

    wb = load_workbook(paths[0])

    try:

        ws = wb["Sheet1"]

        assert ws["D25"].value == "=D22+D23"

        assert ws["G25"].value == "=C25-F25"

        assert ws["B26"].value == (
            "INTERNAL DAILY FINANCIAL REPORT"
        )

    finally:
        wb.close()

    with closing(connect_database(db)) as conn:

        assert conn.execute(
            "SELECT COUNT(*) FROM pipeline_runs"
        ).fetchone()[0] == 1


def test_approved_generation_disabled(
    tmp_path, sources, monkeypatch
):

    monkeypatch.setenv(
        "INFINITE_FINANCIAL_REVIEW_ENABLED", "true"
    )

    monkeypatch.setenv(
        "INFINITE_FINANCIAL_DISTRIBUTION_ENABLED", "false"
    )

    db = tmp_path / "disabled.db"

    run = load_database(
        database_path=db,
        sales_path=sources[0],
        returns_path=sources[1],
        mapping_path=sources[2],
    )["run_id"]

    out = tmp_path / "disabled-reports"
    out.mkdir()

    with closing(connect_database(db)) as conn:

        with pytest.raises(
            ValueError,
            match="Financial distribution permission is disabled",
        ):

            review.generate_batch_review(
                conn,
                run,
                DAY,
                sources,
                out,
                approved=True,
            )

    assert not list(out.iterdir())


def test_approved_generation_blocks_financial_warnings(
    tmp_path, sources, monkeypatch
):

    monkeypatch.setenv(
        "INFINITE_FINANCIAL_REVIEW_ENABLED", "true"
    )

    monkeypatch.setenv(
        "INFINITE_FINANCIAL_DISTRIBUTION_ENABLED", "true"
    )

    import src.financial_report_review as generator

    monkeypatch.setattr(
        generator,
        "warnings",
        lambda report: ["Unresolved financial warning"],
    )

    db = tmp_path / "warnings.db"

    run = load_database(
        database_path=db,
        sales_path=sources[0],
        returns_path=sources[1],
        mapping_path=sources[2],
    )["run_id"]

    out = tmp_path / "warning-reports"
    out.mkdir()

    with closing(connect_database(db)) as conn:

        with pytest.raises(
            ValueError,
            match="Unresolved financial warnings",
        ):

            review.generate_batch_review(
                conn,
                run,
                DAY,
                sources,
                out,
                approved=True,
            )

    assert not list(out.iterdir())


def test_review_generation_preserved_with_distribution_enabled(
    tmp_path, sources, monkeypatch
):

    monkeypatch.setenv(
        "INFINITE_FINANCIAL_REVIEW_ENABLED", "true"
    )

    monkeypatch.setenv(
        "INFINITE_FINANCIAL_DISTRIBUTION_ENABLED", "true"
    )

    db = tmp_path / "review.db"

    run = load_database(
        database_path=db,
        sales_path=sources[0],
        returns_path=sources[1],
        mapping_path=sources[2],
    )["run_id"]

    out = tmp_path / "review-reports"
    out.mkdir()

    with closing(connect_database(db)) as conn:

        paths = review.generate_batch_review(
            conn,
            run,
            DAY,
            sources,
            out,
        )

    wb = load_workbook(paths[1])

    try:

        assert wb["Sheet1"]["B26"].value == (
            "REVIEW ONLY - NOT FOR DISTRIBUTION"
        )

    finally:
        wb.close()
