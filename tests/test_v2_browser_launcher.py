"""V2 browser download prevention must preserve legacy behavior."""

from pathlib import Path
import runpy

import pytest


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def configure_environment(tmp_path, monkeypatch):
    namespace = runpy.run_path(
        str(ROOT / "scripts" / "desktop_launcher.py")
    )

    configure = namespace["configure_whatsapp_environment"]

    monkeypatch.setitem(
        configure.__globals__,
        "whatsapp_config_path",
        lambda: tmp_path / "whatsapp.json",
    )

    return configure


@pytest.mark.parametrize("initial", [None, "false", "true"])
def test_v2_enforces_skip_download(
    configure_environment, initial
):
    environment = {
        "WHATSAPP_V2_ACCOUNT_MODE": "true",
        "INFINITE_TRUSTED_WORKSTATION_MODE": "false",
        "INFINITE_LOCAL_REPORTING_ENABLED": "false",
        "INFINITE_RUNTIME_PROFILE": "local",
    }

    if initial is not None:
        environment["PUPPETEER_SKIP_DOWNLOAD"] = initial

    configure_environment(environment)

    assert environment["PUPPETEER_SKIP_DOWNLOAD"] == "true"

    assert environment[
        "WHATSAPP_V2_REPORT_DELIVERY_ENABLED"
    ] == "false"

    assert environment[
        "INFINITE_V2_FINANCIAL_DISTRIBUTION_ENABLED"
    ] == "false"


@pytest.mark.parametrize("initial", [None, "false", "true"])
def test_legacy_preserves_existing_download_environment(
    configure_environment, initial
):
    environment = {
        "WHATSAPP_V2_ACCOUNT_MODE": "false",
        "INFINITE_TRUSTED_WORKSTATION_MODE": "false",
        "INFINITE_LOCAL_REPORTING_ENABLED": "false",
        "INFINITE_RUNTIME_PROFILE": "local",
    }

    if initial is not None:
        environment["PUPPETEER_SKIP_DOWNLOAD"] = initial

    configure_environment(environment)

    assert environment.get("PUPPETEER_SKIP_DOWNLOAD") == initial
