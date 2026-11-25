"""Business mapping engine for sales and returns."""

from pathlib import Path
import json
import math

import pandas as pd

from src.ingestion import load_sales, load_returns
from src.cleaning import clean_sales, clean_returns


PROJECT_ROOT = Path(__file__).resolve().parents[1]

CONFIG_PATH = (
    PROJECT_ROOT
    / "config"
    / "business_mapping.json"
)

MAPPING_COLUMNS = [
    "Reporting Entity",
    "Sector",
    "Segment",
]


class MappingError(ValueError):
    """Raised when business mapping validation fails."""


def normalize(value):
    """Standardize source labels for matching."""

    if pd.isna(value):
        return ""

    return " ".join(
        str(value).strip().split()
    ).casefold()


def load_mapping_config(path=CONFIG_PATH):
    """Read and validate business mapping configuration."""

    path = Path(path)

    if not path.is_file():
        raise FileNotFoundError(
            "Business mapping configuration not found."
        )

    with path.open("r", encoding="utf-8-sig") as file:
        config = json.load(file)

    required_keys = [
        "schema_version",
        "approval_status",
        "location_mapping",
        "blocked_locations",
        "reporting_entities",
        "reporting_groups",
    ]

    for key in required_keys:

        if key not in config:
            raise MappingError(
                f"Missing configuration key: {key}"
            )

    if config["schema_version"] != 1:
        raise MappingError(
            "Unsupported mapping schema version."
        )

    resolved = config["location_mapping"]
    blocked = config["blocked_locations"]
    entities = config["reporting_entities"]

    if set(resolved).intersection(blocked):
        raise MappingError(
            "A source exists in resolved and blocked mappings."
        )

    for source in list(resolved) + list(blocked):

        if not source or normalize(source) != source:
            raise MappingError(
                "Invalid normalized source label."
            )

    for entity in resolved.values():

        if entity not in entities:
            raise MappingError(
                "Mapping refers to an unknown reporting entity."
            )

    for entity, details in entities.items():

        if not details.get("sector"):
            raise MappingError(
                "Reporting entity has no sector."
            )

        if not details.get("segment"):
            raise MappingError(
                "Reporting entity has no segment."
            )

    for group, members in config["reporting_groups"].items():

        if len(members) != len(set(members)):
            raise MappingError(
                f"Duplicate members in reporting group: {group}"
            )

        if not set(members).issubset(entities):
            raise MappingError(
                f"Unknown member in reporting group: {group}"
            )

    return config


def map_transactions(
    dataframe,
    source_column,
    config,
    dataset_name,
):
    """Add reporting classifications without losing records."""

    df = dataframe.copy(deep=True)

    if source_column not in df.columns:
        raise MappingError(
            f"{dataset_name}: Missing source column."
        )

    if any(column in df.columns for column in MAPPING_COLUMNS):
        raise MappingError(
            f"{dataset_name}: Mapping columns already exist."
        )

    source_keys = df[source_column].map(normalize)

    resolved = config["location_mapping"]
    blocked = config["blocked_locations"]
    entities = config["reporting_entities"]

    blocked_mask = source_keys.isin(blocked)

    if blocked_mask.any():

        raise MappingError(
            f"{dataset_name}: "
            f"{int(blocked_mask.sum())} transactions "
            "contain blocked locations. Review required."
        )

    unmapped_mask = ~source_keys.isin(resolved)

    if unmapped_mask.any():

        raise MappingError(
            f"{dataset_name}: "
            f"{int(unmapped_mask.sum())} transactions "
            "contain unmapped locations."
        )

    df["Reporting Entity"] = source_keys.map(resolved)

    df["Sector"] = df["Reporting Entity"].map(
        lambda entity: entities[entity]["sector"]
    )

    df["Segment"] = df["Reporting Entity"].map(
        lambda entity: entities[entity]["segment"]
    )

    if df[MAPPING_COLUMNS].isna().any().any():
        raise MappingError(
            f"{dataset_name}: Incomplete classifications."
        )

    if len(df) != len(dataframe):
        raise MappingError(
            f"{dataset_name}: Transaction count changed."
        )

    return df


def map_sales(dataframe, config=None):
    """Apply business mapping to sales."""

    if config is None:
        config = load_mapping_config()

    return map_transactions(
        dataframe,
        "Location",
        config,
        "Sales",
    )


def map_returns(dataframe, config=None):
    """Apply business mapping to returns."""

    if config is None:
        config = load_mapping_config()

    return map_transactions(
        dataframe,
        "Warehouse",
        config,
        "Returns",
    )


def verify_reconciliation(
    original,
    mapped,
    numeric_columns,
):
    """Confirm mapping did not change transaction values."""

    if len(original) != len(mapped):
        raise MappingError(
            "Transaction count reconciliation failed."
        )

    pd.testing.assert_frame_equal(
        original,
        mapped.loc[:, original.columns],
    )

    for column in numeric_columns:

        before = original[column].sum()
        after = mapped[column].sum()

        if not math.isclose(
            float(before),
            float(after),
            rel_tol=0,
            abs_tol=0.005,
        ):
            raise MappingError(
                f"Financial reconciliation failed: {column}"
            )

    return True


def print_summary(name, df):
    """Print aggregate mapping results."""

    print(f"\n=== {name} MAPPING SUMMARY ===")

    print(f"Rows: {len(df):,}")
    print("Reporting entities:", df["Reporting Entity"].nunique())

    print("\nTRANSACTIONS BY SECTOR:")
    print(df["Sector"].value_counts().to_string())

    print("\nTRANSACTIONS BY SEGMENT:")
    print(df["Segment"].value_counts().to_string())

    print("\nMapping coverage: PASSED")
    print("Missing classifications: 0")


def main():
    """Run mapping and verify financial preservation."""

    config = load_mapping_config()

    clean_sales_data = clean_sales(load_sales())
    clean_returns_data = clean_returns(load_returns())

    sales = map_sales(
        clean_sales_data,
        config,
    )

    returns = map_returns(
        clean_returns_data,
        config,
    )

    verify_reconciliation(
        clean_sales_data,
        sales,
        [
            "Sales Amount",
            "Cost Amount",
            "Sold Qty",
        ],
    )

    verify_reconciliation(
        clean_returns_data,
        returns,
        [
            "Sale Amount",
            "Cost Amount",
            "Return Qty",
        ],
    )

    print_summary("SALES", sales)
    print_summary("RETURNS", returns)

    print("\n=== FINAL VALIDATION ===")

    print("Sales rows preserved:", len(sales) == len(clean_sales_data))
    print("Returns rows preserved:", len(returns) == len(clean_returns_data))

    print("Sales output columns:", len(sales.columns))
    print("Returns output columns:", len(returns.columns))

    print("Original transaction values: PRESERVED")
    print("Financial reconciliation: PASSED")

    print(
        "Business approval:",
        config["approval_status"],
    )

    print("\nBUSINESS MAPPING: SUCCESSFUL")


if __name__ == "__main__":
    main()
