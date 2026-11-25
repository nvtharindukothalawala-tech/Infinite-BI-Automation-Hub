"""Automated tests for the business mapping engine."""

import copy
import json

import pandas as pd
import pytest

from src.ingestion import (
    RAW_DIR,
    load_sales,
    load_returns,
)

from src.cleaning import (
    clean_sales,
    clean_returns,
)

from src.mapping import (
    CONFIG_PATH,
    MAPPING_COLUMNS,
    MappingError,
    normalize,
    load_mapping_config,
    map_sales,
    map_returns,
    verify_reconciliation,
)


@pytest.fixture
def mapping_config():

    return {
        "schema_version": 1,
        "approval_status": "pending_business_review",

        "location_mapping": {
            "test sales outlet": "Test Brand A",
            "test return warehouse": "Test Brand A",
            "another sales outlet": "Test Brand B",
        },

        "blocked_locations": {
            "restricted warehouse": {
                "reason": "Restricted location",
                "targets": [],
            },
        },

        "reporting_entities": {
            "Test Brand A": {
                "sector": "Fashion",
                "segment": "Test Fashion Segment",
            },
            "Test Brand B": {
                "sector": "Non-Fashion",
                "segment": "Non-Fashion",
            },
        },

        "reporting_groups": {
            "FASHION": ["Test Brand A"],
            "NON FASHION": ["Test Brand B"],
            "GRAND TOTAL": [
                "Test Brand A",
                "Test Brand B",
            ],
        },
    }


@pytest.fixture
def sales_data():

    return pd.DataFrame({
        "Bill No": ["TEST-001", "TEST-001"],
        "Location": [
            "Test Sales Outlet",
            "Another Sales Outlet",
        ],
        "Sales Amount": [1000.00, 2000.00],
        "Cost Amount": [500.00, 1000.00],
        "Sold Qty": [1, 2],
    })


@pytest.fixture
def returns_data():

    return pd.DataFrame({
        "Bill No": ["TEST-001"],
        "Warehouse": ["Test Return Warehouse"],
        "Sale Amount": [100.00],
        "Cost Amount": [50.00],
        "Return Qty": [1],
    })


def write_config(path, config):

    path.write_text(
        json.dumps(config),
        encoding="utf-8",
    )

    return path


def test_normalize():

    assert normalize("  TEST Sales   Outlet ") == (
        "test sales outlet"
    )

    assert normalize(None) == ""
    assert normalize("   ") == ""


def test_valid_configuration(tmp_path, mapping_config):

    path = write_config(
        tmp_path / "mapping.json",
        mapping_config,
    )

    result = load_mapping_config(path)

    assert result == mapping_config


def test_missing_configuration(tmp_path):

    with pytest.raises(FileNotFoundError):

        load_mapping_config(
            tmp_path / "missing.json"
        )


def test_invalid_schema_version(tmp_path, mapping_config):

    mapping_config["schema_version"] = 999

    path = write_config(
        tmp_path / "mapping.json",
        mapping_config,
    )

    with pytest.raises(MappingError):
        load_mapping_config(path)


def test_missing_configuration_key(tmp_path, mapping_config):

    del mapping_config["reporting_entities"]

    path = write_config(
        tmp_path / "mapping.json",
        mapping_config,
    )

    with pytest.raises(MappingError):
        load_mapping_config(path)


def test_conflicting_configuration(tmp_path, mapping_config):

    mapping_config["blocked_locations"][
        "test sales outlet"
    ] = {
        "reason": "Conflict",
        "targets": [],
    }

    path = write_config(
        tmp_path / "mapping.json",
        mapping_config,
    )

    with pytest.raises(MappingError):
        load_mapping_config(path)


def test_unknown_reporting_entity(tmp_path, mapping_config):

    mapping_config["location_mapping"][
        "test sales outlet"
    ] = "Unknown Brand"

    path = write_config(
        tmp_path / "mapping.json",
        mapping_config,
    )

    with pytest.raises(MappingError):
        load_mapping_config(path)


def test_duplicate_group_members(tmp_path, mapping_config):

    mapping_config["reporting_groups"][
        "FASHION"
    ] = ["Test Brand A", "Test Brand A"]

    path = write_config(
        tmp_path / "mapping.json",
        mapping_config,
    )

    with pytest.raises(MappingError):
        load_mapping_config(path)


def test_sales_mapping(sales_data, mapping_config):

    result = map_sales(
        sales_data,
        mapping_config,
    )

    assert result["Reporting Entity"].tolist() == [
        "Test Brand A",
        "Test Brand B",
    ]

    assert result["Sector"].tolist() == [
        "Fashion",
        "Non-Fashion",
    ]

    assert len(result) == len(sales_data)


def test_returns_mapping(returns_data, mapping_config):

    result = map_returns(
        returns_data,
        mapping_config,
    )

    assert result.iloc[0]["Reporting Entity"] == (
        "Test Brand A"
    )

    assert result.iloc[0]["Sector"] == "Fashion"

    assert len(result) == len(returns_data)


def test_case_and_whitespace(sales_data, mapping_config):

    sales_data.loc[0, "Location"] = (
        "  TEST Sales   Outlet  "
    )

    result = map_sales(
        sales_data,
        mapping_config,
    )

    assert result.iloc[0]["Reporting Entity"] == (
        "Test Brand A"
    )


def test_unmapped_location(sales_data, mapping_config):

    sales_data.loc[0, "Location"] = "Unknown Outlet"

    with pytest.raises(MappingError):

        map_sales(
            sales_data,
            mapping_config,
        )


def test_blocked_location(returns_data, mapping_config):

    returns_data.loc[0, "Warehouse"] = (
        "Restricted Warehouse"
    )

    with pytest.raises(MappingError):

        map_returns(
            returns_data,
            mapping_config,
        )


def test_missing_source_column(sales_data, mapping_config):

    sales_data = sales_data.drop(
        columns=["Location"]
    )

    with pytest.raises(MappingError):

        map_sales(
            sales_data,
            mapping_config,
        )


def test_existing_mapping_columns(sales_data, mapping_config):

    mapped = map_sales(
        sales_data,
        mapping_config,
    )

    with pytest.raises(MappingError):

        map_sales(
            mapped,
            mapping_config,
        )


def test_original_dataframe_preserved(
    sales_data,
    mapping_config,
):

    original = sales_data.copy(deep=True)

    map_sales(
        sales_data,
        mapping_config,
    )

    pd.testing.assert_frame_equal(
        original,
        sales_data,
    )


def test_financial_reconciliation(
    sales_data,
    mapping_config,
):

    mapped = map_sales(
        sales_data,
        mapping_config,
    )

    assert verify_reconciliation(
        sales_data,
        mapped,
        [
            "Sales Amount",
            "Cost Amount",
            "Sold Qty",
        ],
    )


def test_reconciliation_detects_changed_values(
    sales_data,
    mapping_config,
):

    mapped = map_sales(
        sales_data,
        mapping_config,
    )

    mapped.loc[0, "Sales Amount"] = 9999.00

    with pytest.raises(AssertionError):

        verify_reconciliation(
            sales_data,
            mapped,
            ["Sales Amount"],
        )


@pytest.mark.skipif(
    not CONFIG_PATH.is_file()
    or not (RAW_DIR / "sales.xlsx").is_file()
    or not (RAW_DIR / "returns.xlsx").is_file(),
    reason="Local business configuration or exports unavailable",
)
def test_actual_mapping_integration():

    config = load_mapping_config()

    original_sales = clean_sales(load_sales())
    original_returns = clean_returns(load_returns())

    sales = map_sales(
        original_sales,
        config,
    )

    returns = map_returns(
        original_returns,
        config,
    )

    assert len(sales) == len(original_sales)
    assert len(returns) == len(original_returns)

    assert sales.shape[1] == 29
    assert returns.shape[1] == 23

    assert sales[MAPPING_COLUMNS].notna().all().all()
    assert returns[MAPPING_COLUMNS].notna().all().all()

    assert verify_reconciliation(
        original_sales,
        sales,
        [
            "Sales Amount",
            "Cost Amount",
            "Sold Qty",
        ],
    )

    assert verify_reconciliation(
        original_returns,
        returns,
        [
            "Sale Amount",
            "Cost Amount",
            "Return Qty",
        ],
    )
