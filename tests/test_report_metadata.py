"""Tests for centralized report metadata."""

import sqlite3

import pytest

from src.report_metadata import (
    format_local_time,
    build_report_metadata,
)


@pytest.mark.parametrize(
    "value,expected",
    [
        (
            "2026-01-02T09:30:00+00:00",
            "2026-01-02 03:00:00 PM",
        ),
        (
            "2026-01-02T09:30:00Z",
            "2026-01-02 03:00:00 PM",
        ),
        (
            "2026-01-02T15:00:00",
            "2026-01-02 03:00:00 PM",
        ),
        (
            "2026-01-02T22:00:00+00:00",
            "2026-01-03 03:30:00 AM",
        ),
        (None, "Not available"),
        ("", "Not available"),
    ],
)
def test_local_time(value, expected):

    assert format_local_time(value) == expected


@pytest.fixture
def connection():

    conn = sqlite3.connect(":memory:")

    conn.executescript("""
        CREATE TABLE pipeline_runs (
            run_id INTEGER PRIMARY KEY,
            loaded_at_utc TEXT
        );

        CREATE TABLE fact_sales (
            run_id INTEGER,
            date_id TEXT,
            transaction_at TEXT
        );

        CREATE TABLE fact_returns (
            run_id INTEGER,
            date_id TEXT
        );

        INSERT INTO pipeline_runs VALUES
            (1, '2026-01-02T10:00:00+00:00'),
            (2, '2026-01-02T11:00:00+00:00');

        INSERT INTO fact_sales VALUES
            (1, '2026-01-02', '2026-01-02T12:00:00'),
            (1, '2026-01-02', '2026-01-02T13:00:00'),
            (2, '2026-01-02', '2026-01-02T14:00:00');

        INSERT INTO fact_returns VALUES
            (1, '2026-01-01'),
            (1, '2026-01-03'),
            (2, '2026-01-02');
    """)

    yield conn

    conn.close()


def test_latest_sale(connection):

    metadata = build_report_metadata(
        connection, 1, "2026-01-02"
    )

    assert metadata["latest_sale"] == (
        "2026-01-02T13:00:00"
    )


def test_snapshot_isolation(connection):

    metadata = build_report_metadata(
        connection, 2, "2026-01-02"
    )

    assert metadata["latest_sale"] == (
        "2026-01-02T14:00:00"
    )


def test_future_return_excluded(connection):

    metadata = build_report_metadata(
        connection, 1, "2026-01-02"
    )

    assert metadata["latest_return_date"] == (
        "2026-01-01"
    )


def test_snapshot_load_time(connection):

    metadata = build_report_metadata(
        connection, 1, "2026-01-02"
    )

    assert metadata["snapshot_loaded_local"] == (
        "2026-01-02 03:30:00 PM"
    )


def test_missing_sales(connection):

    metadata = build_report_metadata(
        connection, 1, "2026-01-01"
    )

    assert metadata["latest_sale"] is None

    assert metadata["latest_sale_local"] == (
        "Not available"
    )


def test_unknown_snapshot(connection):

    with pytest.raises(ValueError):

        build_report_metadata(
            connection, 999, "2026-01-02"
        )


def test_unverified_export_metadata(connection):

    metadata = build_report_metadata(
        connection, 1, "2026-01-02"
    )

    assert metadata["export_captured_at"] is None

    assert metadata["source_completeness_verified"] is False


def test_timezone_metadata(connection):

    metadata = build_report_metadata(
        connection, 1, "2026-01-02"
    )

    assert metadata["timezone"] == "Asia/Colombo"

    assert metadata["generated_utc"].endswith("+00:00")
