"""Archived report API regression tests."""

import hashlib
import secrets
import json

from datetime import date
from io import BytesIO

import pytest

from PIL import Image
from openpyxl import Workbook, load_workbook
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.services import reports


REPORT_DATE = "2026-01-02"
BATCH_ID = "fictional_test_batch"
RUN_ID = 1

STEM = f"daily_update_{REPORT_DATE}_run_{RUN_ID}"


@pytest.fixture
def report_archive(tmp_path):

    batch = tmp_path / BATCH_ID
    directory = batch / "reports"

    directory.mkdir(parents=True)

    image_path = directory / f"{STEM}.png"

    Image.new(
        "RGB",
        (200, 100),
        "white",
    ).save(image_path)

    formula_path = directory / f"{STEM}.xlsx"

    workbook = Workbook()
    sheet = workbook.active

    sheet["A1"] = "Fictional revenue"
    sheet["A2"] = 100
    sheet["A3"] = 50
    sheet["A4"] = "=SUM(A2:A3)"

    workbook.save(formula_path)
    workbook.close()

    values_path = directory / f"{STEM}_values.xlsx"

    workbook = Workbook()
    sheet = workbook.active

    sheet["A1"] = "Fictional revenue"
    sheet["A2"] = 100
    sheet["A3"] = 50
    sheet["A4"] = 150

    workbook.save(values_path)
    workbook.close()

    entries = []

    for path in (
        image_path,
        formula_path,
        values_path,
    ):

        content = path.read_bytes()

        entries.append({
            "filename": path.name,
            "archived_path":
                f"reports/{path.name}",
            "size_bytes": len(content),
            "sha256":
                hashlib.sha256(content).hexdigest(),
        })

    manifest = {
        "schema_version": 1,
        "batch_id": BATCH_ID,
        "report_date": REPORT_DATE,
        "run_id": RUN_ID,
        "status": "COMPLETED",
        "report_status": "DEVELOPMENT ONLY",
        "reports": entries,
    }

    manifest_path = batch / "manifest.json"

    manifest_path.write_text(
        json.dumps(manifest),
        encoding="utf-8",
    )

    image_entry = entries[0]

    metadata = {
        "batch_id": BATCH_ID,
        "report_date": REPORT_DATE,
        "run_id": RUN_ID,
        "report_status": "DEVELOPMENT ONLY",
        "completed_at_utc":
            "2026-01-02T06:00:00+00:00",
        "filename": image_path.name,
        "size_bytes": image_entry["size_bytes"],
        "width": 200,
        "height": 100,
        "sha256": image_entry["sha256"],
        "integrity_verified": True,
        "batch_confirmed": True,
        "source_completeness_verified": False,
        "export_captured_at": None,
        "distribution_enabled": False,
    }

    return {
        "manifest_path": manifest_path,
        "manifest": manifest,
        "metadata": metadata,
        "image": image_path,
        "formula": formula_path,
        "values": values_path,
    }


@pytest.fixture
def client(monkeypatch, report_archive):

    token = secrets.token_urlsafe(48)

    monkeypatch.setenv(
        "INFINITE_REPORT_API_TOKEN",
        token,
    )

    def fake_report_context(report_date):

        if report_date != date.fromisoformat(
            REPORT_DATE
        ):

            raise reports.ArchivedReportError(
                "Fictional report unavailable."
            )

        return (
            report_archive["manifest_path"],
            report_archive["manifest"],
            report_archive["metadata"],
        )

    monkeypatch.setattr(
        reports,
        "get_report_context",
        fake_report_context,
    )

    with TestClient(
        app,
        base_url="http://127.0.0.1",
        headers={"X-API-Key": token},
    ) as test_client:

        yield test_client


def get_metadata(client):

    result = client.get(
        "/api/reports/latest",
        params={"report_date": REPORT_DATE},
    )

    assert result.status_code == 200

    return result.json()


def test_report_metadata(client):

    data = get_metadata(client)

    assert data["batch_id"] == BATCH_ID
    assert data["run_id"] == RUN_ID
    assert data["integrity_verified"] is True


def test_report_safety_metadata(client):

    data = get_metadata(client)

    assert data["report_status"] == "DEVELOPMENT ONLY"
    assert data["distribution_enabled"] is False
    assert data["source_completeness_verified"] is False


def test_png_preview(client):

    metadata = get_metadata(client)

    result = client.get(
        metadata["preview_url"]
    )

    assert result.status_code == 200

    assert result.headers[
        "content-type"
    ].startswith("image/png")

    with Image.open(
        BytesIO(result.content)
    ) as image:

        assert image.size == (200, 100)

        image.verify()


@pytest.mark.parametrize(
    "variant",
    ["formula", "values"],
)
def test_excel_download(client, variant):

    metadata = get_metadata(client)

    result = client.get(
        metadata[f"{variant}_download_url"]
    )

    assert result.status_code == 200

    assert "attachment;" in result.headers[
        "Content-Disposition"
    ]

    workbook = load_workbook(
        BytesIO(result.content),
        read_only=True,
        data_only=False,
    )

    try:

        cell = workbook.active["A4"]

        if variant == "formula":

            assert cell.data_type == "f"

        else:

            assert cell.value == 150
            assert cell.data_type != "f"

    finally:

        workbook.close()


@pytest.mark.parametrize(
    "field",
    [
        "preview_url",
        "formula_download_url",
        "values_download_url",
    ],
)
def test_download_integrity(client, field):

    metadata = get_metadata(client)

    result = client.get(metadata[field])

    assert result.status_code == 200

    actual_hash = hashlib.sha256(
        result.content
    ).hexdigest()

    assert actual_hash == result.headers[
        "X-Report-SHA256"
    ]

    assert result.headers[
        "X-Distribution-Enabled"
    ] == "false"

    assert result.headers[
        "Cache-Control"
    ] == "no-store"


def test_missing_report(client):

    result = client.get(
        "/api/reports/latest",
        params={"report_date": "2099-01-01"},
    )

    assert result.status_code == 409


def test_invalid_batch(client):

    result = client.get(
        "/api/reports/image",
        params={
            "report_date": REPORT_DATE,
            "batch_id": "wrong-batch",
        },
    )

    assert result.status_code == 409


def test_invalid_variant(client):

    result = client.get(
        "/api/reports/download",
        params={
            "report_date": REPORT_DATE,
            "batch_id": BATCH_ID,
            "variant": "invalid",
        },
    )

    assert result.status_code == 422


@pytest.mark.parametrize(
    "variant",
    ["image", "formula", "values"],
)
def test_modified_file_rejected(
    client,
    report_archive,
    variant,
):

    metadata = get_metadata(client)

    path = report_archive[variant]

    content = path.read_bytes()

    # Change content while preserving its size.
    modified = bytes([content[0] ^ 1]) + content[1:]

    path.write_bytes(modified)

    field = (
        "preview_url"
        if variant == "image"
        else f"{variant}_download_url"
    )

    result = client.get(metadata[field])

    assert result.status_code == 409


def test_missing_file_rejected(
    client,
    report_archive,
):

    metadata = get_metadata(client)

    report_archive["values"].unlink()

    result = client.get(
        metadata["values_download_url"]
    )

    assert result.status_code == 409


def test_duplicate_manifest_entry_rejected(
    client,
    report_archive,
):

    metadata = get_metadata(client)

    entries = report_archive["manifest"]["reports"]

    entries.append(entries[0].copy())

    result = client.get(
        metadata["preview_url"]
    )

    assert result.status_code == 409


def test_path_traversal_rejected(
    client,
    report_archive,
):

    metadata = get_metadata(client)

    entry = report_archive["manifest"]["reports"][0]

    entry["archived_path"] = "../../outside.png"

    result = client.get(
        metadata["preview_url"]
    )

    assert result.status_code == 409


def test_report_files_unchanged(
    client,
    report_archive,
):

    metadata = get_metadata(client)

    before = {
        variant: hashlib.sha256(
            report_archive[variant].read_bytes()
        ).hexdigest()
        for variant in ("image", "formula", "values")
    }

    for field in (
        "preview_url",
        "formula_download_url",
        "values_download_url",
    ):

        assert client.get(
            metadata[field]
        ).status_code == 200

    after = {
        variant: hashlib.sha256(
            report_archive[variant].read_bytes()
        ).hexdigest()
        for variant in ("image", "formula", "values")
    }

    assert before == after
