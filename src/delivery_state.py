"""Controlled manual report delivery status transitions."""

from src.delivery_history import (
    DELIVERY_DB,
    initialize_database,
    connect_database,
    utc_now,
)


class DeliveryStateError(RuntimeError):
    pass


def transition_delivery(
    delivery_key,
    expected_status,
    new_status,
    report_sha256,
    destination,
    db_path=DELIVERY_DB,
):

    allowed_transitions = {
        ("PENDING", "PREPARED"),
        ("PREPARED", "SENT"),
    }

    if (
        expected_status,
        new_status,
    ) not in allowed_transitions:

        raise DeliveryStateError(
            "Invalid delivery status transition."
        )

    if not isinstance(destination, str) or not destination.strip():

        raise DeliveryStateError(
            "Destination is required."
        )

    destination = destination.strip()

    initialize_database(db_path)

    connection = connect_database(db_path)

    try:

        connection.execute("BEGIN IMMEDIATE")

        row = connection.execute("""
            SELECT *
            FROM deliveries
            WHERE delivery_key = ?
        """, (delivery_key,)).fetchone()

        if row is None:

            raise DeliveryStateError(
                "Delivery record not found."
            )

        if row["delivery_status"] == "SENT":

            raise DeliveryStateError(
                "Duplicate delivery: report already marked as sent."
            )

        if (
            row["delivery_status"] == "BLOCKED"
            or row["distribution_enabled"] != 1
            or row["report_status"] == "DEVELOPMENT ONLY"
        ):

            raise DeliveryStateError(
                "Company distribution is blocked."
            )

        if row["sha256"] != report_sha256:

            raise DeliveryStateError(
                "Report hash mismatch."
            )

        if row["delivery_status"] != expected_status:

            raise DeliveryStateError(
                "Unexpected delivery status."
            )

        if (
            new_status == "SENT"
            and row["destination"] != destination
        ):

            raise DeliveryStateError(
                "Destination does not match prepared delivery."
            )

        now = utc_now()

        if new_status == "PREPARED":

            connection.execute("""
                UPDATE deliveries
                SET delivery_status = 'PREPARED',
                    prepared_at_utc = ?,
                    updated_at_utc = ?,
                    destination = ?
                WHERE delivery_key = ?
            """, (
                now,
                now,
                destination,
                delivery_key,
            ))

        elif new_status == "SENT":

            connection.execute("""
                UPDATE deliveries
                SET delivery_status = 'SENT',
                    sent_at_utc = ?,
                    updated_at_utc = ?,
                    notes = 'Manually confirmed by user.'
                WHERE delivery_key = ?
            """, (
                now,
                now,
                delivery_key,
            ))

        result = connection.execute("""
            SELECT *
            FROM deliveries
            WHERE delivery_key = ?
        """, (delivery_key,)).fetchone()

        connection.commit()

        return dict(result)

    except Exception:

        connection.rollback()
        raise

    finally:

        connection.close()


def mark_prepared(
    delivery_key,
    report_sha256,
    destination,
    db_path=DELIVERY_DB,
):

    return transition_delivery(
        delivery_key,
        "PENDING",
        "PREPARED",
        report_sha256,
        destination,
        db_path,
    )


def mark_sent(
    delivery_key,
    report_sha256,
    destination,
    confirmed=False,
    db_path=DELIVERY_DB,
):

    if confirmed is not True:

        raise DeliveryStateError(
            "Explicit manual sending confirmation required."
        )

    return transition_delivery(
        delivery_key,
        "PREPARED",
        "SENT",
        report_sha256,
        destination,
        db_path,
    )
