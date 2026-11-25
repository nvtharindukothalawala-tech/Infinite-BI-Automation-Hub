"""Regression tests for scheduler delivery integration."""

from unittest.mock import patch, MagicMock

from src.scheduler import run_scheduler


def make_pair():

    return {
        "sales": MagicMock(),
        "returns": MagicMock(),
    }


def test_empty_scheduler_does_not_trigger_delivery():

    with (
        patch(
            "src.scheduler.check_readiness",
            return_value=("EMPTY", None),
        ),
        patch(
            "src.scheduler.subprocess.run"
        ) as batch,
        patch(
            "src.scheduler_delivery.process_delivery"
        ) as delivery,
    ):

        result = run_scheduler(execute=False)

        assert result == 0

        batch.assert_not_called()

        delivery.assert_not_called()


def test_delivery_registration_dry_run():

    from src.scheduler_delivery import process_delivery

    report = {
        "delivery_key": "2026-11-25:run:999999",
    }

    record = {
        "delivery_status": "BLOCKED",
        "report_hash_matches": True,
    }

    with (
        patch(
            "src.scheduler_delivery.select_report",
            return_value=report,
        ),
        patch(
            "src.scheduler_delivery.register_report",
            return_value=record,
        ),
        patch(
            "src.scheduler_delivery.build_notification",
            return_value={},
        ),
        patch(
            "src.scheduler_delivery.claim_notification"
        ) as claim,
        patch(
            "src.scheduler_delivery.launch_notification"
        ) as launch,
    ):

        result = process_delivery(
            report_date="2026-11-25",
            show=False,
        )

        assert result["notification_status"] == "DRY_RUN"

        assert result["distribution_enabled"] is False

        claim.assert_not_called()

        launch.assert_not_called()


def test_duplicate_notification_is_skipped():

    from src.scheduler_delivery import process_delivery

    with (
        patch(
            "src.scheduler_delivery.select_report",
            return_value={
                "delivery_key": "FICTIONAL_TEST"
            },
        ),
        patch(
            "src.scheduler_delivery.register_report",
            return_value={
                "delivery_status": "BLOCKED",
                "report_hash_matches": True,
            },
        ),
        patch(
            "src.scheduler_delivery.build_notification",
            return_value={},
        ),
        patch(
            "src.scheduler_delivery.claim_notification",
            return_value=False,
        ),
        patch(
            "src.scheduler_delivery.launch_notification"
        ) as launch,
    ):

        result = process_delivery(show=True)

        assert (
            result["notification_status"]
            == "DUPLICATE_SKIPPED"
        )

        launch.assert_not_called()


def test_notification_launch_failure_is_recorded():

    import pytest

    from src.scheduler_delivery import process_delivery

    with (
        patch(
            "src.scheduler_delivery.select_report",
            return_value={
                "delivery_key": "FICTIONAL_TEST"
            },
        ),
        patch(
            "src.scheduler_delivery.register_report",
            return_value={
                "delivery_status": "BLOCKED",
                "report_hash_matches": True,
            },
        ),
        patch(
            "src.scheduler_delivery.build_notification",
            return_value={},
        ),
        patch(
            "src.scheduler_delivery.claim_notification",
            return_value=True,
        ),
        patch(
            "src.scheduler_delivery.launch_notification",
            side_effect=RuntimeError("Simulated failure"),
        ),
        patch(
            "src.scheduler_delivery.update_notification_status"
        ) as update,
    ):

        with pytest.raises(RuntimeError):

            process_delivery(show=True)

        assert update.call_args.args[1] == (
            "FAILED_REVIEW_REQUIRED"
        )


def test_modified_report_hash_blocks_notification():

    from src.scheduler_delivery import process_delivery

    with (
        patch(
            "src.scheduler_delivery.select_report",
            return_value={
                "delivery_key": "FICTIONAL_TEST"
            },
        ),
        patch(
            "src.scheduler_delivery.register_report",
            return_value={
                "delivery_status": "BLOCKED",
                "report_hash_matches": False,
            },
        ),
        patch(
            "src.scheduler_delivery.build_notification",
            return_value={},
        ),
        patch(
            "src.scheduler_delivery.launch_notification"
        ) as launch,
    ):

        result = process_delivery(show=True)

        assert (
            result["notification_status"]
            == "HASH_MISMATCH"
        )

        launch.assert_not_called()


def test_successful_batch_triggers_delivery():

    with (
        patch(
            "src.scheduler.check_readiness",
            return_value=("READY", make_pair()),
        ),
        patch(
            "src.scheduler.subprocess.run",
            return_value=MagicMock(
                returncode=0,
                stdout="Batch completed",
                stderr="",
            ),
        ) as batch,
        patch(
            "src.scheduler_delivery.process_delivery",
            return_value={
                "delivery_key": "FICTIONAL_TEST",
                "delivery_status": "BLOCKED",
                "notification_status": "LAUNCHED",
            },
        ) as delivery,
    ):

        result = run_scheduler(execute=True)

        assert result == 0

        batch.assert_called_once()

        delivery.assert_called_once()

        assert delivery.call_args.kwargs["show"] is True


def test_delivery_failure_does_not_fail_completed_batch():

    with (
        patch(
            "src.scheduler.check_readiness",
            return_value=("READY", make_pair()),
        ),
        patch(
            "src.scheduler.subprocess.run",
            return_value=MagicMock(
                returncode=0,
                stdout="Batch completed",
                stderr="",
            ),
        ),
        patch(
            "src.scheduler_delivery.process_delivery",
            side_effect=RuntimeError(
                "Simulated delivery failure"
            ),
        ) as delivery,
    ):

        result = run_scheduler(execute=True)

        assert result == 0

        delivery.assert_called_once()


def test_failed_batch_does_not_trigger_delivery():

    with (
        patch(
            "src.scheduler.check_readiness",
            return_value=("READY", make_pair()),
        ),
        patch(
            "src.scheduler.subprocess.run",
            return_value=MagicMock(
                returncode=1,
                stdout="",
                stderr="Simulated batch failure",
            ),
        ),
        patch(
            "src.scheduler_delivery.process_delivery"
        ) as delivery,
    ):

        result = run_scheduler(execute=True)

        assert result == 1

        delivery.assert_not_called()

