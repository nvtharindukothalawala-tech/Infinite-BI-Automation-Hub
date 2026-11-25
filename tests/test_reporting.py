"""Automated tests for management reporting."""

from contextlib import closing
from pathlib import Path
import copy
import json

import pytest

from src.database import (
    DATABASE_PATH,
    connect_database,
    initialize_database,
    file_hash,
)

from src.mapping import CONFIG_PATH

from src.revenue import (
    RevenueMetrics,
    reconcile_metrics,
    sum_metrics,
)

from src.reporting import (
    ReportingError,
    validate_snapshot_config,
    complete_reporting_entities,
    calculate_reporting_groups,
    validate_reporting_groups,
    build_management_report,
)


@pytest.fixture
def config():

    return {
        "schema_version": 1,
        "approval_status": "pending_business_review",

        "location_mapping": {
            "test outlet a": "Brand A",
            "test outlet b": "Brand B",
            "test outlet c": "Brand C",
        },

        "blocked_locations": {},

        "reporting_entities": {
            "Brand A": {
                "sector": "Fashion",
                "segment": "Test Fashion",
            },
            "Brand B": {
                "sector": "Non-Fashion",
                "segment": "Non-Fashion",
            },
            "Brand C": {
                "sector": "Fashion",
                "segment": "Test Fashion",
            },
        },

        "reporting_groups": {
            "FASHION": ["Brand A", "Brand C"],
            "NON FASHION": ["Brand B"],
            "GRAND TOTAL": [
                "Brand A",
                "Brand B",
                "Brand C",
            ],
            "CUSTOM BRAND TOTAL": [
                "Brand A",
                "Brand B",
            ],
        },
    }


@pytest.fixture
def active_entities():

    return {
        "Brand A": {
            "sector": "Fashion",
            "segment": "Test Fashion",

            "metrics": RevenueMetrics(
                sales_rows=2,
                returns_rows=1,
                gross_sales_cents=100000,
                returns_cents=10000,
                sales_cost_cents=60000,
                returns_cost_cents=5000,
                sold_qty=10,
                return_qty=1,
            ),
        },

        "Brand B": {
            "sector": "Non-Fashion",
            "segment": "Non-Fashion",

            "metrics": RevenueMetrics(
                sales_rows=1,
                gross_sales_cents=50000,
                sales_cost_cents=30000,
                sold_qty=5,
            ),
        },
    }


@pytest.fixture
def connection(tmp_path):

    path = tmp_path / "reporting_test.db"

    with closing(connect_database(path)) as conn:

        initialize_database(conn)

        yield conn


def write_config(path, config):

    path.write_text(
        json.dumps(config),
        encoding="utf-8",
    )

    return path


def create_run(connection, mapping_path):

    cursor = connection.execute(
        """
        INSERT INTO pipeline_runs (
            sales_sha256,
            returns_sha256,
            mapping_sha256,
            loaded_at_utc,
            sales_row_count,
            returns_row_count
        )
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            "a" * 64,
            "b" * 64,
            file_hash(mapping_path),
            "2026-11-25T00:00:00+00:00",
            0,
            0,
        ),
    )

    connection.commit()

    return cursor.lastrowid


def test_include_inactive_entities(
    active_entities, config
):

    result = complete_reporting_entities(
        active_entities,
        config,
    )

    assert len(result) == 3

    assert result["Brand C"]["metrics"] == (
        RevenueMetrics()
    )


def test_active_metrics_preserved(
    active_entities, config
):

    result = complete_reporting_entities(
        active_entities,
        config,
    )

    assert result["Brand A"] == active_entities["Brand A"]

    assert result["Brand B"] == active_entities["Brand B"]


def test_unknown_entity(active_entities, config):

    active_entities["Unknown Brand"] = (
        active_entities["Brand A"]
    )

    with pytest.raises(ReportingError):

        complete_reporting_entities(
            active_entities,
            config,
        )


def test_classification_mismatch(
    active_entities, config
):

    active_entities["Brand A"]["sector"] = (
        "Non-Fashion"
    )

    with pytest.raises(ReportingError):

        complete_reporting_entities(
            active_entities,
            config,
        )


def test_group_calculation(active_entities, config):

    entities = complete_reporting_entities(
        active_entities,
        config,
    )

    groups = calculate_reporting_groups(
        entities,
        config,
    )

    assert len(groups) == 4

    assert groups["FASHION"].net_sales_cents == 90000

    assert groups["NON FASHION"].net_sales_cents == 50000

    assert groups["GRAND TOTAL"].net_sales_cents == 140000


def test_custom_overlapping_group(
    active_entities, config
):

    entities = complete_reporting_entities(
        active_entities,
        config,
    )

    groups = calculate_reporting_groups(
        entities,
        config,
    )

    assert (
        groups["CUSTOM BRAND TOTAL"].net_sales_cents
        == 140000
    )

    assert (
        groups["FASHION"] + groups["NON FASHION"]
        == groups["GRAND TOTAL"]
    )


def test_empty_group(active_entities, config):

    config["reporting_groups"]["EMPTY"] = []

    entities = complete_reporting_entities(
        active_entities,
        config,
    )

    with pytest.raises(ReportingError):

        calculate_reporting_groups(
            entities,
            config,
        )


def test_duplicate_group_members(
    active_entities, config
):

    config["reporting_groups"]["FASHION"] = [
        "Brand A",
        "Brand A",
    ]

    entities = complete_reporting_entities(
        active_entities,
        config,
    )

    with pytest.raises(ReportingError):

        calculate_reporting_groups(
            entities,
            config,
        )


def test_unknown_group_member(
    active_entities, config
):

    config["reporting_groups"]["FASHION"].append(
        "Unknown Brand"
    )

    entities = complete_reporting_entities(
        active_entities,
        config,
    )

    with pytest.raises(ReportingError):

        calculate_reporting_groups(
            entities,
            config,
        )


def test_valid_group_reconciliation(
    active_entities, config
):

    entities = complete_reporting_entities(
        active_entities,
        config,
    )

    groups = calculate_reporting_groups(
        entities,
        config,
    )

    total = sum_metrics(
        details["metrics"]
        for details in entities.values()
    )

    assert validate_reporting_groups(
        entities,
        groups,
        config,
        total,
    )


def test_sector_overlap(active_entities, config):

    config["reporting_groups"]["NON FASHION"].append(
        "Brand A"
    )

    entities = complete_reporting_entities(
        active_entities,
        config,
    )

    groups = calculate_reporting_groups(
        entities,
        config,
    )

    with pytest.raises(ReportingError):

        validate_reporting_groups(
            entities,
            groups,
            config,
            RevenueMetrics(),
        )


def test_missing_sector_coverage(
    active_entities, config
):

    config["reporting_groups"]["FASHION"] = [
        "Brand A"
    ]

    entities = complete_reporting_entities(
        active_entities,
        config,
    )

    groups = calculate_reporting_groups(
        entities,
        config,
    )

    with pytest.raises(ReportingError):

        validate_reporting_groups(
            entities,
            groups,
            config,
            RevenueMetrics(),
        )


def test_invalid_grand_total_coverage(
    active_entities, config
):

    config["reporting_groups"]["GRAND TOTAL"] = [
        "Brand A",
        "Brand B",
    ]

    entities = complete_reporting_entities(
        active_entities,
        config,
    )

    groups = calculate_reporting_groups(
        entities,
        config,
    )

    with pytest.raises(ReportingError):

        validate_reporting_groups(
            entities,
            groups,
            config,
            RevenueMetrics(),
        )


def test_missing_required_group(
    active_entities, config
):

    del config["reporting_groups"]["GRAND TOTAL"]

    entities = complete_reporting_entities(
        active_entities,
        config,
    )

    groups = calculate_reporting_groups(
        entities,
        config,
    )

    with pytest.raises(ReportingError):

        validate_reporting_groups(
            entities,
            groups,
            config,
            RevenueMetrics(),
        )


def test_snapshot_configuration_match(
    connection, tmp_path, config
):

    path = write_config(
        tmp_path / "mapping.json",
        config,
    )

    run_id = create_run(connection, path)

    assert validate_snapshot_config(
        connection,
        run_id,
        path,
    ) == file_hash(path)


def test_changed_snapshot_configuration(
    connection, tmp_path, config
):

    path = write_config(
        tmp_path / "mapping.json",
        config,
    )

    run_id = create_run(connection, path)

    config["approval_status"] = "changed"

    write_config(path, config)

    with pytest.raises(ReportingError):

        validate_snapshot_config(
            connection,
            run_id,
            path,
        )


def test_missing_snapshot(
    connection, tmp_path, config
):

    path = write_config(
        tmp_path / "mapping.json",
        config,
    )

    with pytest.raises(ReportingError):

        validate_snapshot_config(
            connection,
            999,
            path,
        )


def test_empty_management_snapshot(
    connection, tmp_path, config
):

    path = write_config(
        tmp_path / "mapping.json",
        config,
    )

    run_id = create_run(connection, path)

    report = build_management_report(
        connection,
        run_id,
        path,
    )

    assert report["reconciled"] is True

    assert len(report["entities"]) == 3

    assert len(report["inactive_entities"]) == 3

    assert report["total"] == RevenueMetrics()

    assert report["groups"]["GRAND TOTAL"] == (
        RevenueMetrics()
    )

    assert report["approval_status"] == (
        "pending_business_review"
    )


@pytest.mark.skipif(
    not DATABASE_PATH.is_file()
    or not CONFIG_PATH.is_file(),
    reason="Local database or mapping unavailable",
)
def test_actual_management_integration():

    with closing(
        connect_database(DATABASE_PATH)
    ) as conn:

        conn.execute("BEGIN")

        row = conn.execute(
            """
            SELECT run_id
            FROM pipeline_runs
            WHERE mapping_sha256 = ?
            ORDER BY run_id DESC
            LIMIT 1
            """,
            (file_hash(CONFIG_PATH),),
        ).fetchone()

        if row is None:
            pytest.skip("No matching local snapshot")

        report = build_management_report(
            conn,
            row[0],
        )

        assert report["reconciled"] is True

        assert reconcile_metrics(
            report["total"],
            report["groups"]["GRAND TOTAL"],
        )

        assert reconcile_metrics(
            report["total"],
            report["groups"]["FASHION"]
            + report["groups"]["NON FASHION"],
        )

        assert reconcile_metrics(
            report["total"],
            sum_metrics(
                details["metrics"]
                for details in report["entities"].values()
            ),
        )
