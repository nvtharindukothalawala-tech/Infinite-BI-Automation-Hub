"""Offline dispatch rehearsal; never writes to production delivery history."""
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import re

from src.whatsapp_gateway import (
    WhatsAppGatewayConfig, reserve_live_delivery, finalize_live_reservation,
)


class AccountDispatchSimulation:
    """A disposable reservation ledger with an injected authorization check.

    The caller supplies fictional report details and an in-memory preflight.
    No transport, archive staging, message ID or actual-send operation exists.
    """

    def __init__(self):
        self._temp = TemporaryDirectory(prefix="ibv-dispatch-rehearsal-")
        self._config = WhatsAppGatewayConfig(
            db_path=Path(self._temp.name) / "simulation.db", gateway_enabled=False,
        )
        self._closed = False

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self._closed = True
        self._temp.cleanup()

    def rehearse(self, *, account_id, group_id, report_date, run_id,
                 approved, source_confirmed, preflight, uncertain=False):
        if self._closed:
            raise RuntimeError("Simulation closed")
        if (not isinstance(account_id, str) or not re.fullmatch(
                r"[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}", account_id)
                or not isinstance(group_id, str) or len(group_id) > 100
                or not re.fullmatch(r"[0-9]+(?:-[0-9]+)?@g\.us", group_id)
                or type(report_date) is not date or type(run_id) is not int or run_id <= 0
                or approved is not True or source_confirmed is not True
                or type(uncertain) is not bool):
            return self._result("REJECTED")

        def authorized():
            response = preflight(account_id, group_id)
            return (isinstance(response, dict)
                    and set(response) == {"id", "groupId", "eligible", "deliveryEnabled"}
                    and response["id"] == account_id and response["groupId"] == group_id
                    and response["eligible"] is True and response["deliveryEnabled"] is False)

        try:
            if not authorized():
                return self._result("REJECTED")
        except Exception:
            return self._result("REJECTED")

        key = f"report-v1-{report_date.isoformat()}-run-{run_id}"
        full_key = f"{key}:{group_id}"
        try:
            won, status = reserve_live_delivery(self._config, key, group_id)
        except Exception:
            return self._result("REVIEW_REQUIRED")
        if not won:
            return self._result("SIMULATED_DUPLICATE" if status == "SIMULATED_COMPLETE" else "REVIEW_REQUIRED")

        # Never release a reservation after a failed or ambiguous final check.
        try:
            status = "SIMULATED_COMPLETE" if authorized() and not uncertain else "REVIEW_REQUIRED"
        except Exception:
            status = "REVIEW_REQUIRED"
        try:
            finalize_live_reservation(self._config, full_key, status)
        except Exception:
            return self._result("REVIEW_REQUIRED")
        return self._result(status)

    @staticmethod
    def _result(status):
        return {"simulation_status": status, "actual_sent": False, "delivery_enabled": False}
