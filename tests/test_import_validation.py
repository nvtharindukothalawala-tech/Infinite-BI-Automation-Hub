"""Tests for import mapping diagnostics."""

import pandas as pd
import pytest

from src.import_validation import find_mapping_issues


@pytest.fixture
def config():

    return {
        "location_mapping": {
            "demo shop": "Demo Brand",
        },
        "blocked_locations": {
            "restricted shop": {
                "reason": "Restricted location",
            },
        },
    }


def test_known_location(config):

    data = pd.DataFrame({
        "Location": ["Demo Shop"],
    })

    assert find_mapping_issues(
        data, "Location", config, "Sales"
    ) == []


def test_unknown_location(config):

    data = pd.DataFrame({
        "Warehouse": ["Unknown Warehouse"],
    })

    result = find_mapping_issues(
        data, "Warehouse", config, "Returns"
    )

    assert len(result) == 1
    assert result[0]["status"] == "UNMAPPED"
    assert result[0]["transaction_count"] == 1


def test_blocked_location(config):

    data = pd.DataFrame({
        "Location": ["Restricted Shop"],
    })

    result = find_mapping_issues(
        data, "Location", config, "Sales"
    )

    assert result[0]["status"] == "BLOCKED"


def test_repeated_unknown_locations(config):

    data = pd.DataFrame({
        "Warehouse": [
            "Unknown Shop",
            "Unknown Shop",
            "Demo Shop",
        ],
    })

    result = find_mapping_issues(
        data, "Warehouse", config, "Returns"
    )

    assert len(result) == 1
    assert result[0]["transaction_count"] == 2


def test_normalized_location(config):

    data = pd.DataFrame({
        "Location": ["  DEMO   SHOP  "],
    })

    assert find_mapping_issues(
        data, "Location", config, "Sales"
    ) == []


def test_multiple_mapping_issues(config):

    data = pd.DataFrame({
        "Location": [
            "Unknown Shop",
            "Restricted Shop",
            "Demo Shop",
        ],
    })

    result = find_mapping_issues(
        data, "Location", config, "Sales"
    )

    assert len(result) == 2

    assert {item["status"] for item in result} == {
        "BLOCKED",
        "UNMAPPED",
    }


def test_original_data_preserved(config):

    data = pd.DataFrame({
        "Location": ["Unknown Shop", "Demo Shop"],
    })

    before = data.copy(deep=True)

    find_mapping_issues(
        data, "Location", config, "Sales"
    )

    pd.testing.assert_frame_equal(data, before)
