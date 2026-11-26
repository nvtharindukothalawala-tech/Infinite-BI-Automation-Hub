"""Tests for isolated Excel import storage."""

from io import BytesIO

import pytest

from openpyxl import Workbook

from src.import_storage import (
    ImportStorageError,
    validate_excel,
    create_session,
    load_session,
    get_session_directory,
)


def excel_bytes(value, sheet="Report"):

    workbook = Workbook()

    worksheet = workbook.active

    worksheet.title = sheet

    worksheet.append(["Demo Header"])

    worksheet.append([value])

    buffer = BytesIO()

    workbook.save(buffer)

    workbook.close()

    return buffer.getvalue()


def test_valid_excel():

    validate_excel(
        "sales.xlsx",
        excel_bytes("Sale"),
    )


def test_invalid_extension():

    with pytest.raises(ImportStorageError):

        validate_excel(
            "sales.exe",
            excel_bytes("Sale"),
        )


def test_path_traversal_filename():

    with pytest.raises(ImportStorageError):

        validate_excel(
            "../sales.xlsx",
            excel_bytes("Sale"),
        )


def test_windows_path_filename():

    with pytest.raises(ImportStorageError):

        validate_excel(
            r"C:\sales.xlsx",
            excel_bytes("Sale"),
        )


def test_invalid_excel_content():

    with pytest.raises(ImportStorageError):

        validate_excel(
            "sales.xlsx",
            b"not an Excel workbook",
        )


def test_empty_file():

    with pytest.raises(ImportStorageError):

        validate_excel("sales.xlsx", b"")


def test_missing_report_worksheet():

    with pytest.raises(ImportStorageError):

        validate_excel(
            "sales.xlsx",
            excel_bytes("Sale", sheet="Wrong Sheet"),
        )


def test_create_and_load_session(tmp_path):

    sales = excel_bytes("Sale")

    returns = excel_bytes("Return")

    result = create_session(
        "sales.xlsx",
        sales,
        "returns.xlsx",
        returns,
        imports_dir=tmp_path,
    )

    assert result["status"] == "UPLOADED"

    session_id = result["session_id"]

    loaded = load_session(
        session_id,
        imports_dir=tmp_path,
    )

    assert loaded == result

    directory = tmp_path / session_id

    assert (directory / "sales.xlsx").read_bytes() == sales

    assert (directory / "returns.xlsx").read_bytes() == returns


def test_duplicate_upload_rejected(tmp_path):

    content = excel_bytes("Same data")

    with pytest.raises(ImportStorageError):

        create_session(
            "sales.xlsx",
            content,
            "returns.xlsx",
            content,
            imports_dir=tmp_path,
        )


def test_sessions_are_isolated(tmp_path):

    sales = excel_bytes("Sale")

    returns = excel_bytes("Return")

    first = create_session(
        "sales.xlsx", sales,
        "returns.xlsx", returns,
        imports_dir=tmp_path,
    )

    second = create_session(
        "sales.xlsx", sales,
        "returns.xlsx", returns,
        imports_dir=tmp_path,
    )

    assert first["session_id"] != second["session_id"]


def test_modified_source_rejected(tmp_path):

    session = create_session(
        "sales.xlsx", excel_bytes("Sale"),
        "returns.xlsx", excel_bytes("Return"),
        imports_dir=tmp_path,
    )

    session_id = session["session_id"]

    path = tmp_path / session_id / "sales.xlsx"

    path.write_bytes(b"modified")

    with pytest.raises(ImportStorageError):

        load_session(
            session_id,
            imports_dir=tmp_path,
        )


def test_invalid_session_path(tmp_path):

    with pytest.raises(ImportStorageError):

        get_session_directory(
            "../archive",
            imports_dir=tmp_path,
        )


def test_file_size_limit(monkeypatch):

    monkeypatch.setattr(
        "src.import_storage.MAX_FILE_BYTES",
        10,
    )

    with pytest.raises(ImportStorageError):

        validate_excel(
            "sales.xlsx",
            b"x" * 11,
        )


def test_archive_size_limit(monkeypatch):

    monkeypatch.setattr(
        "src.import_storage.MAX_UNCOMPRESSED_BYTES",
        10,
    )

    with pytest.raises(ImportStorageError):

        validate_excel(
            "sales.xlsx",
            excel_bytes("Sale"),
        )
