from contextlib import closing

from openpyxl import load_workbook
import pytest

from src.database import (
    connect_database,
    initialize_database,
    load_database,
    file_hash,
)
from src.daily_snapshot_registry import (
    initialize_registry,
    confirm_closing_snapshot,
)
from src.daily_history_validation import validate_daily_history
from src.ingestion import load_sales, load_returns
from src.cleaning import clean_sales, clean_returns
from src.batch_ready import confirm_batch
from src import batch_processor as batch
from src.dump_detector import scan_incoming

from tests.test_financial_review_integration import sources

DAY = "2026-12-09"
NEXT_DAY = "2026-12-10"


def test_complete_one_day_batch(
    tmp_path, sources, monkeypatch
):

    monkeypatch.setenv(
        "INFINITE_FINANCIAL_REVIEW_ENABLED", "true"
    )

    monkeypatch.setenv(
        "INFINITE_DAILY_IMPORT_ENABLED", "true"
    )

    db = tmp_path / "analytics.db"
    archive = tmp_path / "archive"

    with closing(connect_database(db)) as conn:
        initialize_database(conn)
        initialize_registry(conn)

    monkeypatch.setattr(
        batch,
        "connect_database",
        lambda: connect_database(db),
    )

    monkeypatch.setattr(
        batch,
        "load_database",
        lambda **kw: load_database(
            database_path=db, **kw
        ),
    )

    monkeypatch.setattr(
        batch,
        "scan_incoming",
        lambda directory: scan_incoming(
            directory, wait_seconds=0
        ),
    )

    historical_dir = tmp_path / "historical"
    historical_dir.mkdir()

    for path in sources[:2]:
        (historical_dir / path.name).write_bytes(
            path.read_bytes()
        )

    confirm_batch(
        directory=historical_dir,
        report_date=DAY,
    )

    historical = batch.process_batch(
        DAY,
        incoming_dir=historical_dir,
        archive_dir=archive,
        keep_incoming=True,
        require_confirmation=True,
    )

    assert historical["status"] == "COMPLETED"

    with closing(connect_database(db)) as conn:

        from fastapi.testclient import TestClient
        from backend.app.main import app
        from backend.app.config import API_TOKEN_ENVIRONMENT_VARIABLE
        from backend.app.services import snapshots as snapshot_service

        token = "temporary-closing-test-token-1234567890"

        monkeypatch.setenv(
            API_TOKEN_ENVIRONMENT_VARIABLE, token
        )

        monkeypatch.setenv(
            "INFINITE_DAILY_CLOSING_CONFIRM_ENABLED", "true"
        )

        monkeypatch.setattr(
            snapshot_service, "DATABASE_PATH", db
        )

        monkeypatch.setattr(
            snapshot_service, "ARCHIVE_DIR", archive
        )

        headers = {"X-API-Key": token}

        with TestClient(
            app,
            base_url="http://127.0.0.1",
        ) as client:

            response = client.post(
                f"/api/snapshots/daily/{DAY}/confirm",
                headers=headers,
                json={
                    "run_id": historical["run_id"],
                    "source_confirmed": True,
                },
            )

            assert response.status_code == 200, response.text

            closing_result = response.json()

            assert closing_result["status"] == "CONFIRMED_CLOSING"
            assert closing_result["user_source_confirmed"] is True
            assert closing_result["archive_integrity_verified"] is True
            assert closing_result["transaction_replay_verified"] is True
            assert closing_result["source_completeness_verified"] is False
            assert closing_result["distribution_enabled"] is False

            repeated = client.post(
                f"/api/snapshots/daily/{DAY}/confirm",
                headers=headers,
                json={
                    "run_id": historical["run_id"],
                    "source_confirmed": True,
                },
            )

            assert repeated.status_code == 409

        registered = conn.execute(
            """
            SELECT run_id, status
            FROM daily_snapshot_registry
            WHERE business_date = ?
            """,
            (DAY,),
        ).fetchone()

        assert registered[0] == historical["run_id"]
        assert registered[1] == "CONFIRMED_CLOSING"

    # Verify two-day imports against confirmed historical transactions.
    historical_sales = clean_sales(
        load_sales(historical_dir / sources[0].name)
    )

    historical_returns = clean_returns(
        load_returns(historical_dir / sources[1].name)
    )

    import pandas as pd
    from src.daily_snapshot_registry import DailySnapshotError

    previous_sales = historical_sales[
        historical_sales["Date"].dt.strftime("%Y-%m-%d") == DAY
    ].copy()

    previous_returns = historical_returns[
        historical_returns["Return Date"].dt.strftime("%Y-%m-%d") == DAY
    ].copy()

    current_sales = previous_sales.copy()
    current_sales["Date"] = (
        current_sales["Date"] + pd.Timedelta(days=1)
    )

    two_day_sales = pd.concat(
        [previous_sales, current_sales],
        ignore_index=True,
    )

    two_day_result = validate_daily_history(
        two_day_sales,
        previous_returns,
        NEXT_DAY,
        file_hash(sources[2]),
        database_path=db,
        archive_dir=archive,
    )

    assert two_day_result["import_mode"] == "TWO_DAY"
    assert two_day_result["historical_returns_check"]["checked"] is True

    consistency = two_day_result["historical_transaction_check"]

    assert consistency["checked"] is True
    assert consistency["run_id"] == historical["run_id"]
    assert consistency["sales_rows"] == len(previous_sales)
    assert consistency["returns_rows"] == len(previous_returns)

    # Reordered transactions must remain valid.
    reordered = validate_daily_history(
        two_day_sales.iloc[::-1],
        previous_returns.iloc[::-1],
        NEXT_DAY,
        file_hash(sources[2]),
        database_path=db,
        archive_dir=archive,
    )

    assert reordered == two_day_result

    # A changed historical bill must be rejected,
    # even when revenue and transaction counts are unchanged.
    changed_sales = two_day_sales.copy()

    changed_sales.loc[
        changed_sales.index[0], "Bill No"
    ] = "CHANGED-HISTORICAL-BILL"

    with pytest.raises(
        DailySnapshotError,
        match="Historical sales transactions differ",
    ):
        validate_daily_history(
            changed_sales,
            previous_returns,
            NEXT_DAY,
            file_hash(sources[2]),
            database_path=db,
            archive_dir=archive,
        )

    # Historical validation must not insert another snapshot.
    with closing(connect_database(db)) as conn:

        assert conn.execute(
            "SELECT COUNT(*) FROM pipeline_runs"
        ).fetchone()[0] == 1

    incoming = tmp_path / "current"
    incoming.mkdir()

    sales_path = incoming / "sales.xlsx"
    returns_path = incoming / "returns.xlsx"

    sales_path.write_bytes(sources[0].read_bytes())
    returns_path.write_bytes(sources[1].read_bytes())

    wb = load_workbook(sales_path)
    ws = wb["Report"]

    headers = [
        cell.value for cell in ws[1]
    ]

    date_column = headers.index("Date") + 1

    for row in range(ws.max_row, 1, -1):

        value = str(
            ws.cell(row, date_column).value
        )

        if not value.startswith(DAY):
            ws.delete_rows(row)
        else:
            ws.cell(
                row, date_column
            ).value = NEXT_DAY + " 10:00:00"

    wb.save(sales_path)
    wb.close()

    sales = clean_sales(load_sales(sales_path))
    returns = clean_returns(load_returns(returns_path))

    resolved = validate_daily_history(
        sales,
        returns,
        NEXT_DAY,
        file_hash(sources[2]),
        database_path=db,
        archive_dir=archive,
    )

    assert resolved["import_mode"] == "ONE_DAY"

    assert (
        resolved["historical_snapshot"]["run_id"]
        == historical["run_id"]
    )

    confirm_batch(
        directory=incoming,
        report_date=NEXT_DAY,
    )

    manifest = batch.process_batch(
        NEXT_DAY,
        incoming_dir=incoming,
        archive_dir=archive,
        keep_incoming=True,
        require_confirmation=True,
        expected_daily_history=resolved,
    )

    assert manifest["status"] == "COMPLETED"
    assert manifest["financial_review_only"] is True

    assert manifest["run_id"] != historical["run_id"]

    values = (
        archive
        / NEXT_DAY
        / manifest["batch_id"]
        / "reports"
        / (
            f"daily_update_{NEXT_DAY}_"
            f"run_{manifest['run_id']}_values.xlsx"
        )
    )

    wb = load_workbook(values)

    try:
        ws = wb["Sheet1"]

        actual = [
            ws[f"{column}25"].value
            for column in "CDEFG"
        ]

        assert actual == [200, 1, 200, 200, 0]

    finally:
        wb.close()

    with closing(connect_database(db)) as conn:

        assert conn.execute(
            "SELECT COUNT(*) FROM pipeline_runs"
        ).fetchone()[0] == 2

        assert conn.execute(
            "SELECT COUNT(*) FROM fact_sales"
        ).fetchone()[0] == 5

    # Reject a changed historical snapshot selection.
    from copy import deepcopy
    from src.dump_validator import DumpValidationError
    from src.batch_processor import BatchProcessingError

    changed = deepcopy(resolved)
    changed["historical_snapshot"]["run_id"] = -1

    with pytest.raises(
        DumpValidationError,
        match="Historical import selection changed",
    ):
        batch.process_batch(
            NEXT_DAY,
            incoming_dir=incoming,
            archive_dir=archive,
            keep_incoming=True,
            require_confirmation=True,
            expected_daily_history=changed,
        )

    # Reject a one-day import when the feature is disabled.
    monkeypatch.delenv(
        "INFINITE_DAILY_IMPORT_ENABLED",
        raising=False,
    )

    with pytest.raises(
        BatchProcessingError,
        match="Daily import requires confirmed financial review mode",
    ):
        batch.process_batch(
            NEXT_DAY,
            incoming_dir=incoming,
            archive_dir=archive,
            keep_incoming=True,
            require_confirmation=True,
            expected_daily_history=resolved,
        )

    monkeypatch.setenv(
        "INFINITE_DAILY_IMPORT_ENABLED", "true"
    )

    # Reject a one-day import without explicit confirmation.
    with pytest.raises(
        BatchProcessingError,
        match="Daily import requires confirmed financial review mode",
    ):
        batch.process_batch(
            NEXT_DAY,
            incoming_dir=incoming,
            archive_dir=archive,
            keep_incoming=True,
            require_confirmation=False,
            expected_daily_history=resolved,
        )

    # Rejected imports must not modify transaction storage.
    with closing(connect_database(db)) as conn:

        assert conn.execute(
            "SELECT COUNT(*) FROM pipeline_runs"
        ).fetchone()[0] == 2

        assert conn.execute(
            "SELECT COUNT(*) FROM fact_sales"
        ).fetchone()[0] == 5

    # Reprocess the identical one-day export.
    repeated = batch.process_batch(
        NEXT_DAY,
        incoming_dir=incoming,
        archive_dir=archive,
        keep_incoming=True,
        require_confirmation=True,
        expected_daily_history=resolved,
    )

    assert repeated["status"] == "COMPLETED"
    assert repeated["run_id"] == manifest["run_id"]
    assert repeated["financial_review_only"] is True

    with closing(connect_database(db)) as conn:

        assert conn.execute(
            "SELECT COUNT(*) FROM pipeline_runs"
        ).fetchone()[0] == 2

        assert conn.execute(
            "SELECT COUNT(*) FROM fact_sales"
        ).fetchone()[0] == 5
