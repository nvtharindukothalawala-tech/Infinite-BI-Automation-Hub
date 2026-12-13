"""Offline rehearsal tests using fictional accounts and isolated SQLite."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Barrier

import pytest

from src.account_dispatch_simulation import AccountDispatchSimulation

A = "01234567-89ab-4cde-8123-456789abcdef"
B = "11234567-89ab-4cde-8123-456789abcdef"
G = "123@g.us"


def preflight(account, group):
    return dict(id=account, groupId=group, eligible=True, deliveryEnabled=False)


def run(sim, **changes):
    data = dict(account_id=A, group_id=G, report_date=date(2026, 12, 13), run_id=1,
                approved=True, source_confirmed=True, preflight=preflight)
    data.update(changes)
    result = sim.rehearse(**data)
    assert result["actual_sent"] is False and result["delivery_enabled"] is False
    return result["simulation_status"]


def test_success_duplicate_and_independent_keys():
    with AccountDispatchSimulation() as sim:
        assert run(sim) == "SIMULATED_COMPLETE"
        assert run(sim, account_id=B) == "SIMULATED_DUPLICATE"
        assert run(sim, group_id="456@g.us") == "SIMULATED_COMPLETE"
        assert run(sim, run_id=2) == "SIMULATED_COMPLETE"


@pytest.mark.parametrize("change", [{"approved": False}, {"source_confirmed": 1},
    {"account_id": "invalid"}, {"group_id": "123@c.us"}, {"run_id": True}])
def test_invalid_request_never_checks_destination(change):
    def forbidden(*args):
        pytest.fail("Unexpected preflight")
    with AccountDispatchSimulation() as sim:
        assert run(sim, preflight=forbidden, **change) == "REJECTED"
        assert not sim._config.db_path.exists()


@pytest.mark.parametrize("change", [{"id": B}, {"groupId": "456@g.us"},
    {"eligible": 1}, {"deliveryEnabled": True}, {"secret": "private"}])
def test_invalid_preflight_never_reserves(change):
    with AccountDispatchSimulation() as sim:
        assert run(sim, preflight=lambda a, g: {**preflight(a, g), **change}) == "REJECTED"
        assert not sim._config.db_path.exists()


def test_final_authorization_change_blocks_retry():
    calls = []
    def changed(a, g):
        calls.append(a)
        return {**preflight(a, g), "eligible": len(calls) == 1}
    with AccountDispatchSimulation() as sim:
        assert run(sim, preflight=changed) == "REVIEW_REQUIRED"
        assert len(calls) == 2
        assert run(sim, account_id=B) == "REVIEW_REQUIRED"


def test_uncertain_result_blocks_retry():
    with AccountDispatchSimulation() as sim:
        assert run(sim, uncertain=True) == "REVIEW_REQUIRED"
        assert run(sim) == "REVIEW_REQUIRED"


def test_concurrent_accounts_only_one_completes():
    with AccountDispatchSimulation() as sim:
        barrier = Barrier(8)
        def invoke(i):
            barrier.wait(timeout=10)
            return run(sim, account_id=A if i % 2 else B)
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(invoke, range(8)))
        assert results.count("SIMULATED_COMPLETE") == 1
        assert set(results) <= {"SIMULATED_COMPLETE", "SIMULATED_DUPLICATE", "REVIEW_REQUIRED"}
        assert run(sim) == "SIMULATED_DUPLICATE"


def test_disposable_database():
    with AccountDispatchSimulation() as sim:
        path = sim._config.db_path
        assert run(sim) == "SIMULATED_COMPLETE"
        assert path.exists()
    assert not path.exists()
    with pytest.raises(RuntimeError):
        run(sim)
