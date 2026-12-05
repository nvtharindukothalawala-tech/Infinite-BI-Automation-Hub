"""Import API integration tests using isolated fictional data."""

import json
from io import BytesIO

import pytest

from openpyxl import Workbook
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.routers import imports as import_router

from src.ingestion import SALES_COLUMNS, RETURNS_COLUMNS

from src.import_storage import (
    create_session,
    load_session,
    get_session_directory,
)

from src.import_validation import validate_import

from src.import_confirmation import (
    persist_validation,
    confirm_import,
)



TOKEN = "synthetic-test-token-" + "x" * 40

HEADERS = {"X-API-Key": TOKEN}

REPORT_DATE = "2026-11-26"


def workbook_bytes(columns, rows):

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Report"

    worksheet.append(columns)

    for row in rows:
        worksheet.append([
            row.get(column)
            for column in columns
        ])

    buffer = BytesIO()

    workbook.save(buffer)
    workbook.close()

    return buffer.getvalue()



def sales_bytes(location="Demo Shop", *, include_previous_day=True):

    transaction = {
        "Bill No": "DEMO-S001",
        "Location": location,
        "Product": "Demo Product",
        "Date": "2026-11-26 10:00:00",
        "Delivery Amount": 0,
        "Cost Price": 500,
        "Sales Price": 1000,
        "Discount": 0,
        "Sold Qty": 1,
        "Cost Amount": 500,
        "Sales Amount": 1000,
        "VAT Amount": 180,
        "Total (incl. VAT)": 1180,
    }

    previous_transaction = {
        **transaction,
        "Bill No": "DEMO-S002",
        "Date": "2026-11-25 10:00:00",
    }

    transactions = [previous_transaction, transaction] if include_previous_day else [transaction]
    total = sum(row["Sales Amount"] for row in transactions)

    return workbook_bytes(
        SALES_COLUMNS + [
            "VAT Amount",
            "Total (incl. VAT)",
        ],
        [
            {
                "Bill No": "Page Total",
                "Sales Amount": total,
            },
            {
                "Bill No": "Grand Total",
                "Sales Amount": total,
            },
            *transactions,
        ],
    )



def returns_bytes():

    return workbook_bytes(
        RETURNS_COLUMNS,
        [
            {
                "#": 1,
                "Return Code": "DEMO-R001",
                "Bill No": "DEMO-S001",
                "Warehouse": "Demo Shop",
                "Product Description": "Demo Product",
                "Return Date": "2026-11-26",
                "Created On": "2026-11-26",
                "Delivery Amount": 0,
                "Cost Price": 100,
                "Sale Price": 200,
                "Discount": 0,
                "Return Qty": 1,
                "Cost Amount": 100,
                "Sale Amount": 200,
            },
        ],
    )


@pytest.fixture
def client(tmp_path, monkeypatch):

    storage = tmp_path / "imports"

    mapping_path = tmp_path / "mapping.json"

    mapping = {
        "schema_version": 1,
        "approval_status": "pending_business_review",
        "location_mapping": {
            "demo shop": "Demo Brand",
        },
        "blocked_locations": {},
        "reporting_entities": {
            "Demo Brand": {
                "sector": "Fashion",
                "segment": "Demo",
            },
        },
        "reporting_groups": {
            "GRAND TOTAL": ["Demo Brand"],
        },
    }

    mapping_path.write_text(
        json.dumps(mapping),
        encoding="utf-8",
    )

    monkeypatch.setenv(
        "INFINITE_REPORT_API_TOKEN",
        TOKEN,
    )

    monkeypatch.setattr(
        import_router,
        "create_session",
        lambda *args: create_session(
            *args,
            imports_dir=storage,
        ),
    )

    monkeypatch.setattr(
        import_router,
        "load_session",
        lambda session_id: load_session(
            session_id,
            imports_dir=storage,
        ),
    )

    monkeypatch.setattr(
        import_router,
        "get_session_directory",
        lambda session_id: get_session_directory(
            session_id,
            imports_dir=storage,
        ),
    )

    monkeypatch.setattr(
        import_router,
        "validate_import",
        lambda *args: validate_import(
            *args,
            mapping_path=mapping_path,
        ),
    )

    # Persistent confirmation test isolation

    monkeypatch.setenv(
        "INFINITE_IMPORT_CONFIRM_ENABLED",
        "false",
    )

    monkeypatch.setattr(
        import_router,
        "persist_validation",
        lambda *args: persist_validation(
            *args,
            imports_dir=storage,
            mapping_path=mapping_path,
        ),
    )

    monkeypatch.setattr(
        import_router,
        "confirm_import",
        lambda **kwargs: confirm_import(
            **kwargs,
            imports_dir=storage,
            mapping_path=mapping_path,
        ),
    )

    with TestClient(
        app,
        base_url="http://localhost",
    ) as test_client:

        yield test_client


def upload(client, location="Demo Shop", *, include_previous_day=True):

    return client.post(
        "/api/imports/upload",
        headers=HEADERS,
        files={
            "sales": (
                "demo_sales.xlsx",
                sales_bytes(location, include_previous_day=include_previous_day),
            ),
            "returns": (
                "demo_returns.xlsx",
                returns_bytes(),
            ),
        },
    )


def test_successful_excel_upload(client):

    response = upload(client)

    assert response.status_code == 201, response.text

    result = response.json()

    assert result["status"] == "UPLOADED"
    assert result["processing_enabled"] is False
    assert result["distribution_enabled"] is False
    assert len(result["session_id"]) == 32


def test_session_details(client):

    result = upload(client).json()

    session_id = result["session_id"]

    response = client.get(
        f"/api/imports/{session_id}",
        headers=HEADERS,
    )

    assert response.status_code == 200

    assert response.json()["session_id"] == session_id


def test_complete_import_validation(client):

    session_id = upload(client).json()["session_id"]

    response = client.post(
        f"/api/imports/{session_id}/validate",
        headers=HEADERS,
        json={"report_date": REPORT_DATE},
    )

    assert response.status_code == 200, response.text

    result = response.json()["validation"]

    assert result["status"] == "VALIDATED"
    assert result["sales"]["rows"] == 2
    assert result["sales"]["report_day_rows"] == 1
    assert result["sales"]["first_date"] == "2026-11-25"
    assert result["sales"]["last_date"] == REPORT_DATE
    assert result["returns"]["rows"] == 1
    assert result["summary_rows_removed"] == 2
    assert len(result["excluded_sales_columns"]) == 2
    assert result["financial_reconciliation"] is True
    assert result["mapping_issues"] == []
    assert result["source_completeness_verified"] is False


def test_unknown_warehouse_or_location(client):

    session_id = upload(
        client,
        location="Unknown Shop",
    ).json()["session_id"]

    response = client.post(
        f"/api/imports/{session_id}/validate",
        headers=HEADERS,
        json={"report_date": REPORT_DATE},
    )

    assert response.status_code == 200, response.text

    result = response.json()["validation"]

    assert result["status"] == "REVIEW_REQUIRED"

    assert result["mapping_issues"][0]["status"] == (
        "UNMAPPED"
    )

    assert result["financial_reconciliation"] is False


def test_invalid_reporting_period(client):

    session_id = upload(client).json()["session_id"]

    response = client.post(
        f"/api/imports/{session_id}/validate",
        headers=HEADERS,
        json={"report_date": "2026-10-31"},
    )

    assert response.status_code == 422


def test_missing_session(client):

    response = client.get(
        "/api/imports/" + "0" * 32,
        headers=HEADERS,
    )

    assert response.status_code == 404


def test_missing_upload_file(client):

    response = client.post(
        "/api/imports/upload",
        headers=HEADERS,
        files={
            "sales": (
                "sales.xlsx",
                sales_bytes(),
            ),
        },
    )

    assert response.status_code == 422


def test_invalid_excel_upload(client):

    response = client.post(
        "/api/imports/upload",
        headers=HEADERS,
        files={
            "sales": (
                "sales.xlsx",
                b"invalid",
            ),
            "returns": (
                "returns.xlsx",
                returns_bytes(),
            ),
        },
    )

    assert response.status_code == 422


def test_upload_requires_authentication(client):

    response = client.post(
        "/api/imports/upload",
        files={
            "sales": (
                "sales.xlsx",
                sales_bytes(),
            ),
            "returns": (
                "returns.xlsx",
                returns_bytes(),
            ),
        },
    )

    assert response.status_code == 401


def test_processing_remains_disabled(client):

    session_id = upload(client).json()["session_id"]

    for action in ("confirm", "process"):

        response = client.post(
            f"/api/imports/{session_id}/{action}",
            headers=HEADERS,
            json={
                "validation_id": "0" * 32,
                "report_date": REPORT_DATE,
                "confirmed": True,
            },
        )

        assert response.status_code == 403


def test_persistent_validation_identity(client):

    session_id = upload(client).json()["session_id"]

    response = client.post(
        f"/api/imports/{session_id}/validate",
        headers=HEADERS,
        json={"report_date": REPORT_DATE},
    )

    assert response.status_code == 200, response.text

    result = response.json()

    assert len(result["validation_id"]) == 32

    assert result["validated_at_utc"]

    assert result["processing_enabled"] is False


def test_successful_api_confirmation(client, monkeypatch):

    monkeypatch.setenv(
        "INFINITE_IMPORT_CONFIRM_ENABLED",
        "true",
    )

    session_id = upload(client).json()["session_id"]

    validation = client.post(
        f"/api/imports/{session_id}/validate",
        headers=HEADERS,
        json={"report_date": REPORT_DATE},
    )

    assert validation.status_code == 200

    response = client.post(
        f"/api/imports/{session_id}/confirm",
        headers=HEADERS,
        json={
            "validation_id": validation.json()["validation_id"],
            "report_date": REPORT_DATE,
            "confirmed": True,
        },
    )

    assert response.status_code == 200, response.text

    result = response.json()

    assert result["confirmation"]["status"] == "CONFIRMED"

    assert result["processing_enabled"] is False


def test_api_confirmation_without_approval(client, monkeypatch):

    monkeypatch.setenv(
        "INFINITE_IMPORT_CONFIRM_ENABLED",
        "true",
    )

    session_id = upload(client).json()["session_id"]

    validation = client.post(
        f"/api/imports/{session_id}/validate",
        headers=HEADERS,
        json={"report_date": REPORT_DATE},
    )

    assert validation.status_code == 200

    response = client.post(
        f"/api/imports/{session_id}/confirm",
        headers=HEADERS,
        json={
            "validation_id": validation.json()["validation_id"],
            "report_date": REPORT_DATE,
            "confirmed": False,
        },
    )

    assert response.status_code == 409


def test_api_confirmation_rejects_unmapped_data(
    client,
    monkeypatch,
):

    monkeypatch.setenv(
        "INFINITE_IMPORT_CONFIRM_ENABLED",
        "true",
    )

    session_id = upload(
        client,
        location="Unknown Shop",
    ).json()["session_id"]

    validation = client.post(
        f"/api/imports/{session_id}/validate",
        headers=HEADERS,
        json={"report_date": REPORT_DATE},
    )

    assert validation.status_code == 200

    response = client.post(
        f"/api/imports/{session_id}/confirm",
        headers=HEADERS,
        json={
            "validation_id": validation.json()["validation_id"],
            "report_date": REPORT_DATE,
            "confirmed": True,
        },
    )

    assert response.status_code == 409


def test_api_confirmation_rejects_string_boolean(
    client,
    monkeypatch,
):

    monkeypatch.setenv(
        "INFINITE_IMPORT_CONFIRM_ENABLED",
        "true",
    )

    session_id = upload(client).json()["session_id"]

    response = client.post(
        f"/api/imports/{session_id}/confirm",
        headers=HEADERS,
        json={
            "validation_id": "0" * 32,
            "report_date": REPORT_DATE,
            "confirmed": "true",
        },
    )

    assert response.status_code == 422


def test_confirmation_does_not_enable_processing(
    client,
    monkeypatch,
):

    monkeypatch.setenv(
        "INFINITE_IMPORT_CONFIRM_ENABLED",
        "true",
    )

    monkeypatch.setenv(
        "INFINITE_IMPORT_EXECUTION_ENABLED",
        "false",
    )

    session_id = upload(client).json()["session_id"]

    response = client.post(
        f"/api/imports/{session_id}/process",
        headers=HEADERS,
        json={
            "validation_id": "0" * 32,
            "report_date": REPORT_DATE,
        },
    )

    assert response.status_code == 403


def test_execution_api_success(client, monkeypatch):

    monkeypatch.setenv(
        "INFINITE_IMPORT_CONFIRM_ENABLED",
        "true",
    )

    monkeypatch.setenv(
        "INFINITE_IMPORT_EXECUTION_ENABLED",
        "true",
    )

    calls = []

    def fake_execution(**kwargs):

        calls.append(kwargs)

        return {
            "status": "COMPLETED",
            "run_id": 1,
            "report_count": 3,
            "distribution_enabled": False,
        }

    monkeypatch.setattr(
        import_router,
        "execute_import",
        fake_execution,
    )

    session_id = upload(client).json()["session_id"]

    response = client.post(
        f"/api/imports/{session_id}/process",
        headers=HEADERS,
        json={
            "validation_id": "a" * 32,
            "report_date": REPORT_DATE,
        },
    )

    assert response.status_code == 200

    assert response.json()["execution"]["status"] == "COMPLETED"

    assert response.json()["distribution_enabled"] is False

    assert calls == [{
        "session_id": session_id,
        "validation_id": "a" * 32,
        "report_date": REPORT_DATE,
    }]


def test_execution_api_requires_authentication(
    client,
    monkeypatch,
):

    monkeypatch.setenv(
        "INFINITE_IMPORT_CONFIRM_ENABLED",
        "true",
    )

    monkeypatch.setenv(
        "INFINITE_IMPORT_EXECUTION_ENABLED",
        "true",
    )

    response = client.post(
        "/api/imports/" + "a" * 32 + "/process",
        json={
            "validation_id": "b" * 32,
            "report_date": REPORT_DATE,
        },
    )

    assert response.status_code == 401


def test_execution_requires_confirmation_feature(
    client,
    monkeypatch,
):

    monkeypatch.setenv(
        "INFINITE_IMPORT_CONFIRM_ENABLED",
        "false",
    )

    monkeypatch.setenv(
        "INFINITE_IMPORT_EXECUTION_ENABLED",
        "true",
    )

    response = client.post(
        "/api/imports/" + "a" * 32 + "/process",
        headers=HEADERS,
        json={
            "validation_id": "b" * 32,
            "report_date": REPORT_DATE,
        },
    )

    assert response.status_code == 403


def test_execution_api_rejects_invalid_identity(
    client,
    monkeypatch,
):

    monkeypatch.setenv(
        "INFINITE_IMPORT_CONFIRM_ENABLED",
        "true",
    )

    monkeypatch.setenv(
        "INFINITE_IMPORT_EXECUTION_ENABLED",
        "true",
    )

    response = client.post(
        "/api/imports/" + "a" * 32 + "/process",
        headers=HEADERS,
        json={
            "validation_id": "invalid",
            "report_date": REPORT_DATE,
        },
    )

    assert response.status_code == 422


def test_execution_api_handles_processing_lock(
    client,
    monkeypatch,
):

    from src.processing_lock import ProcessingLockError

    monkeypatch.setenv(
        "INFINITE_IMPORT_CONFIRM_ENABLED",
        "true",
    )

    monkeypatch.setenv(
        "INFINITE_IMPORT_EXECUTION_ENABLED",
        "true",
    )

    def blocked(**kwargs):

        raise ProcessingLockError("Synthetic lock")

    monkeypatch.setattr(
        import_router,
        "execute_import",
        blocked,
    )

    response = client.post(
        "/api/imports/" + "a" * 32 + "/process",
        headers=HEADERS,
        json={
            "validation_id": "b" * 32,
            "report_date": REPORT_DATE,
        },
    )

    assert response.status_code == 409


def test_execution_api_handles_failure(
    client,
    monkeypatch,
):

    monkeypatch.setenv(
        "INFINITE_IMPORT_CONFIRM_ENABLED",
        "true",
    )

    monkeypatch.setenv(
        "INFINITE_IMPORT_EXECUTION_ENABLED",
        "true",
    )

    def fail(**kwargs):

        raise RuntimeError("Synthetic confidential error")

    monkeypatch.setattr(
        import_router,
        "execute_import",
        fail,
    )

    response = client.post(
        "/api/imports/" + "a" * 32 + "/process",
        headers=HEADERS,
        json={
            "validation_id": "b" * 32,
            "report_date": REPORT_DATE,
        },
    )

    assert response.status_code == 500

    assert "Synthetic confidential error" not in response.text


def test_missing_previous_day_requires_review(client, monkeypatch):
    monkeypatch.setenv("INFINITE_IMPORT_CONFIRM_ENABLED", "true")
    uploaded = upload(client, include_previous_day=False)
    assert uploaded.status_code == 201, uploaded.text
    session_id = uploaded.json()["session_id"]
    response = client.post(
        f"/api/imports/{session_id}/validate",
        headers=HEADERS,
        json={"report_date": REPORT_DATE},
    )
    assert response.status_code == 200, response.text
    record = response.json()
    result = record["validation"]
    assert result["status"] == "REVIEW_REQUIRED"
    assert result["financial_reconciliation"] is True
    assert result["mapping_issues"] == []
    assert result["distribution_enabled"] is False
    assert any("2026-11-25" in warning for warning in result["warnings"])
    confirmation = client.post(
        f"/api/imports/{session_id}/confirm",
        headers=HEADERS,
        json={
            "validation_id": record["validation_id"],
            "report_date": REPORT_DATE,
            "confirmed": True,
        },
    )
    assert confirmation.status_code == 409, confirmation.text
