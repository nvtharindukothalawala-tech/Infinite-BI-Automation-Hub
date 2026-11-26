"""Read-only delivery monitoring service."""

from backend.app.dependencies.database import (
    read_only_database,
)

from backend.app.schemas.deliveries import (
    DeliveryResponse,
    DeliverySummary,
    DeliveryListResponse,
)

from src.delivery_history import DELIVERY_DB


DELIVERY_COLUMNS = """
    d.delivery_key,
    d.report_date,
    d.run_id,
    d.batch_id,
    d.filename,
    d.sha256,
    d.report_status,
    d.delivery_status,
    d.distribution_enabled,
    d.created_at_utc,
    d.updated_at_utc,
    d.prepared_at_utc,
    d.sent_at_utc,
    n.status AS notification_status
"""


def serialize_delivery(row):

    data = dict(row)

    data["delivery_actions_enabled"] = False

    return DeliveryResponse.model_validate(data)


def list_delivery_records():

    with read_only_database(DELIVERY_DB) as connection:

        rows = connection.execute(
            f"""
            SELECT {DELIVERY_COLUMNS}
            FROM deliveries AS d
            LEFT JOIN notification_events AS n
                ON d.delivery_key = n.delivery_key
            ORDER BY
                d.created_at_utc DESC,
                d.delivery_key DESC
            """
        ).fetchall()

    records = [
        serialize_delivery(row)
        for row in rows
    ]

    counts = {
        "blocked": 0,
        "pending": 0,
        "prepared": 0,
        "sent": 0,
    }

    for record in records:

        counts[
            record.delivery_status.lower()
        ] += 1

    return DeliveryListResponse(
        total=len(records),
        summary=DeliverySummary(**counts),
        deliveries=records,
    )


def get_latest_delivery():

    with read_only_database(DELIVERY_DB) as connection:

        row = connection.execute(
            f"""
            SELECT {DELIVERY_COLUMNS}
            FROM deliveries AS d
            LEFT JOIN notification_events AS n
                ON d.delivery_key = n.delivery_key
            ORDER BY
                d.created_at_utc DESC,
                d.delivery_key DESC
            LIMIT 1
            """
        ).fetchone()

    if row is None:
        return None

    return serialize_delivery(row)


def get_delivery_record(delivery_key):

    with read_only_database(DELIVERY_DB) as connection:

        row = connection.execute(
            f"""
            SELECT {DELIVERY_COLUMNS}
            FROM deliveries AS d
            LEFT JOIN notification_events AS n
                ON d.delivery_key = n.delivery_key
            WHERE d.delivery_key = ?
            """,
            (delivery_key,),
        ).fetchone()

    if row is None:
        return None

    return serialize_delivery(row)
