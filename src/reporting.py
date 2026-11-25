"""Management reporting aggregation engine."""

from contextlib import closing
import hmac

from src.database import connect_database, file_hash

from src.mapping import (
    CONFIG_PATH,
    load_mapping_config,
)

from src.revenue import (
    RevenueError,
    RevenueMetrics,
    build_revenue_report,
    sum_metrics,
    reconcile_metrics,
)


class ReportingError(ValueError):
    """Raised when management reporting validation fails."""


def validate_snapshot_config(
    connection,
    run_id,
    mapping_path,
):
    """Ensure reporting uses the original snapshot mapping."""

    row = connection.execute(
        """
        SELECT mapping_sha256
        FROM pipeline_runs
        WHERE run_id = ?
        """,
        (run_id,),
    ).fetchone()

    if row is None:

        raise ReportingError(
            "Requested snapshot does not exist."
        )

    current_hash = file_hash(mapping_path)

    if not hmac.compare_digest(
        row[0],
        current_hash,
    ):

        raise ReportingError(
            "Mapping configuration has changed "
            "since the snapshot was loaded."
        )

    return current_hash


def complete_reporting_entities(
    active_entities,
    config,
):
    """Include configured entities with zero transactions."""

    configured = config["reporting_entities"]

    unknown = set(active_entities) - set(configured)

    if unknown:

        raise ReportingError(
            "Snapshot contains unknown reporting entities."
        )

    result = {}

    for name, classification in configured.items():

        if name in active_entities:

            details = active_entities[name]

            if (
                details["sector"] != classification["sector"]
                or
                details["segment"] != classification["segment"]
            ):

                raise ReportingError(
                    "Snapshot classification mismatch."
                )

            result[name] = details

        else:

            result[name] = {
                "sector": classification["sector"],
                "segment": classification["segment"],
                "metrics": RevenueMetrics(),
            }

    return result


def calculate_reporting_groups(
    entities,
    config,
):
    """Calculate configured management reporting groups."""

    groups = {}

    for group_name, members in (
        config["reporting_groups"].items()
    ):

        if not members:

            raise ReportingError(
                "Reporting group has no members."
            )

        if len(members) != len(set(members)):

            raise ReportingError(
                "Duplicate reporting group members."
            )

        missing = set(members) - set(entities)

        if missing:

            raise ReportingError(
                "Reporting group contains unknown entities."
            )

        groups[group_name] = sum_metrics(
            entities[name]["metrics"]
            for name in members
        )

    return groups


def validate_reporting_groups(
    entities,
    groups,
    config,
    total,
):
    """Validate sector boundaries and grand total."""

    definitions = config["reporting_groups"]

    required = {
        "FASHION",
        "NON FASHION",
        "GRAND TOTAL",
    }

    if not required.issubset(groups):

        raise ReportingError(
            "Required reporting groups are missing."
        )

    fashion = set(definitions["FASHION"])

    non_fashion = set(
        definitions["NON FASHION"]
    )

    grand_total = set(
        definitions["GRAND TOTAL"]
    )

    if fashion.intersection(non_fashion):

        raise ReportingError(
            "Sector reporting groups overlap."
        )

    if fashion.union(non_fashion) != set(entities):

        raise ReportingError(
            "Sector groups do not cover all entities."
        )

    if grand_total != set(entities):

        raise ReportingError(
            "Grand total does not cover all entities."
        )

    expected_fashion = {
        name
        for name, details in entities.items()
        if details["sector"] == "Fashion"
    }

    expected_non_fashion = {
        name
        for name, details in entities.items()
        if details["sector"] == "Non-Fashion"
    }

    if fashion != expected_fashion:

        raise ReportingError(
            "Fashion classification mismatch."
        )

    if non_fashion != expected_non_fashion:

        raise ReportingError(
            "Non-fashion classification mismatch."
        )

    reconcile_metrics(
        total,
        groups["FASHION"] + groups["NON FASHION"],
    )

    reconcile_metrics(
        total,
        groups["GRAND TOTAL"],
    )

    return True


def build_management_report(
    connection,
    run_id,
    mapping_path=CONFIG_PATH,
):
    """Create a reconciled management reporting dataset."""

    original_hash = validate_snapshot_config(
        connection,
        run_id,
        mapping_path,
    )

    config = load_mapping_config(
        mapping_path
    )

    report = build_revenue_report(
        connection,
        run_id,
    )

    entities = complete_reporting_entities(
        report["entities"],
        config,
    )

    groups = calculate_reporting_groups(
        entities,
        config,
    )

    validate_reporting_groups(
        entities,
        groups,
        config,
        report["total"],
    )

    reconcile_metrics(
        report["total"],
        sum_metrics(
            details["metrics"]
            for details in entities.values()
        ),
    )

    if file_hash(mapping_path) != original_hash:

        raise ReportingError(
            "Mapping configuration changed "
            "during report generation."
        )

    inactive_entities = [
        name
        for name, details in entities.items()
        if (
            details["metrics"].sales_rows == 0
            and
            details["metrics"].returns_rows == 0
        )
    ]

    return {
        "run_id": run_id,
        "total": report["total"],
        "entities": entities,
        "groups": groups,
        "sectors": report["sectors"],
        "segments": report["segments"],
        "inactive_entities": inactive_entities,
        "mapping_sha256": original_hash,
        "approval_status": config["approval_status"],
        "reconciled": True,
    }


def main():

    import argparse

    parser = argparse.ArgumentParser(
        description="Build management reporting dataset"
    )

    parser.add_argument(
        "--run-id",
        type=int,
        required=True,
    )

    args = parser.parse_args()

    with closing(connect_database()) as connection:

        # Use a consistent database read transaction.
        connection.execute("BEGIN")

        report = build_management_report(
            connection,
            args.run_id,
        )

    print("\n=== MANAGEMENT REPORTING ENGINE ===")

    print("Snapshot ID:", report["run_id"])

    print(
        "Configured reporting entities:",
        len(report["entities"]),
    )

    print(
        "Management reporting groups:",
        len(report["groups"]),
    )

    print(
        "Inactive reporting entities:",
        len(report["inactive_entities"]),
    )

    print("\n=== MANAGEMENT REPORTING GROUPS ===")

    for name in report["groups"]:

        print(f"{name}: CALCULATED")

    print("\n=== INACTIVE REPORTING ENTITIES ===")

    for name in report["inactive_entities"]:

        print(f"{name}: ZERO TRANSACTIONS")

    print("\n=== REPORTING VALIDATION ===")

    print("Snapshot configuration: MATCHED")
    print("Sector overlap validation: PASSED")
    print("Entity coverage validation: PASSED")
    print("Financial reconciliation: PASSED")
    print("Grand total reconciliation: PASSED")
    print("Report reconciled:", report["reconciled"])
    print("Business approval:", report["approval_status"])

    print("\nMANAGEMENT REPORTING: SUCCESSFUL")


if __name__ == "__main__":
    main()
