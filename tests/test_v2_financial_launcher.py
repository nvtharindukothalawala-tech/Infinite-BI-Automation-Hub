import ast
import ctypes
import json
import os
import re
import secrets

from pathlib import Path
from types import SimpleNamespace

import pytest

from src.financial_distribution import (
    v2_financial_distribution_enabled,
)


ROOT = Path(__file__).resolve().parents[1]

LEGACY_FLAGS = (
    "INFINITE_FINANCIAL_DISTRIBUTION_ENABLED",
    "WHATSAPP_GATEWAY_ENABLED",
    "WHATSAPP_DEV_SEND_ENABLED",
    "WHATSAPP_REPORT_SEND_ENABLED",
    "WHATSAPP_DASHBOARD_TEST_SEND_ENABLED",
)

BASE = {
    "WHATSAPP_V2_ACCOUNT_MODE": "true",
    "INFINITE_LOCAL_REPORTING_ENABLED": "true",
    "INFINITE_TRUSTED_WORKSTATION_MODE": "true",
    "INFINITE_RUNTIME_PROFILE": "local",
    "INFINITE_FINANCIAL_REVIEW_ENABLED": "true",
}


@pytest.fixture
def launcher(tmp_path):
    config = tmp_path / "whatsapp.json"
    config.write_text(
        json.dumps({
            "report_group_id": "123456@g.us",
            "test_group_id": "654321@g.us",
        }),
        encoding="utf-8",
    )

    calls = []
    response = {"value": 7}

    def message_box(*args):
        calls.append(args)
        return response["value"]

    # Execute only the real configuration functions.
    # No GUI, subprocess, browser or application startup.
    source = ROOT / "scripts/desktop_launcher.py"
    tree = ast.parse(
        source.read_text(encoding="utf-8-sig")
    )

    selected = [
        node for node in tree.body
        if isinstance(node, ast.FunctionDef)
        and node.name in (
            "configure_whatsapp_environment",
            "load_environment",
        )
    ]

    assert len(selected) == 2

    module = ast.Module(
        body=selected,
        type_ignores=[],
    )

    env_file = tmp_path / "fictional.env"

    namespace = {
        "json": json,
        "os": os,
        "re": re,
        "secrets": secrets,
        "ctypes": SimpleNamespace(
            windll=SimpleNamespace(
                user32=SimpleNamespace(
                    MessageBoxW=message_box
                )
            )
        ),
        "whatsapp_config_path": lambda: config,
        "WHATSAPP_URL": "http://127.0.0.1:3100",
        "BACKEND_URL": "http://127.0.0.1:8000",
        "ENV_FILE": env_file,
    }

    exec(
        compile(module, str(source), "exec"),
        namespace,
    )

    return SimpleNamespace(
        configure=namespace[
            "configure_whatsapp_environment"
        ],
        load=namespace["load_environment"],
        response=response,
        calls=calls,
        config=config,
        env_file=env_file,
    )


def assert_legacy_disabled(environment):
    assert all(
        environment[key] == "false"
        for key in LEGACY_FLAGS
    )


def test_v2_operator_declines(launcher):
    result = launcher.configure(BASE.copy())

    assert len(launcher.calls) == 1
    assert result["WHATSAPP_V2_REPORT_DELIVERY_ENABLED"] == "false"
    assert result["INFINITE_V2_FINANCIAL_DISTRIBUTION_ENABLED"] == "false"

    assert_legacy_disabled(result)


def test_v2_operator_approves_financial_session(
    launcher, monkeypatch
):
    launcher.response["value"] = 6

    result = launcher.configure(BASE.copy())

    assert len(launcher.calls) == 1
    assert result["WHATSAPP_V2_REPORT_DELIVERY_ENABLED"] == "true"
    assert result["INFINITE_V2_FINANCIAL_DISTRIBUTION_ENABLED"] == "true"

    assert_legacy_disabled(result)

    for key, value in result.items():
        monkeypatch.setenv(key, value)

    assert v2_financial_distribution_enabled()


def test_v2_nonfinancial_session(launcher):
    launcher.response["value"] = 6

    result = launcher.configure({
        **BASE,
        "INFINITE_FINANCIAL_REVIEW_ENABLED": "false",
    })

    assert result["WHATSAPP_V2_REPORT_DELIVERY_ENABLED"] == "true"
    assert result["INFINITE_V2_FINANCIAL_DISTRIBUTION_ENABLED"] == "false"

    assert_legacy_disabled(result)


@pytest.mark.parametrize("key,value", [
    ("INFINITE_LOCAL_REPORTING_ENABLED", "false"),
    ("INFINITE_TRUSTED_WORKSTATION_MODE", "false"),
    ("INFINITE_RUNTIME_PROFILE", "isolated"),
])
def test_unsafe_v2_session_never_prompts(
    launcher, key, value
):
    launcher.response["value"] = 6

    result = launcher.configure({
        **BASE,
        key: value,
    })

    assert not launcher.calls
    assert result["WHATSAPP_V2_REPORT_DELIVERY_ENABLED"] == "false"
    assert result["INFINITE_V2_FINANCIAL_DISTRIBUTION_ENABLED"] == "false"

    assert_legacy_disabled(result)


def test_inherited_delivery_permissions_cleared(
    launcher
):
    environment = {
        **BASE,
        **{key: "true" for key in LEGACY_FLAGS},
        "WHATSAPP_V2_REPORT_DELIVERY_ENABLED": "true",
        "INFINITE_V2_FINANCIAL_DISTRIBUTION_ENABLED": "true",
    }

    result = launcher.configure(environment)

    assert_legacy_disabled(result)

    assert result["WHATSAPP_V2_REPORT_DELIVERY_ENABLED"] == "false"
    assert result["INFINITE_V2_FINANCIAL_DISTRIBUTION_ENABLED"] == "false"


def test_invalid_mode_rejected(launcher):
    with pytest.raises(RuntimeError):
        launcher.configure({
            **BASE,
            "WHATSAPP_V2_ACCOUNT_MODE": "invalid",
        })

    assert not launcher.calls


def test_legacy_operator_approval_preserved(
    launcher
):
    launcher.response["value"] = 6

    result = launcher.configure({
        **BASE,
        "WHATSAPP_V2_ACCOUNT_MODE": "false",
    })

    assert result["INFINITE_FINANCIAL_DISTRIBUTION_ENABLED"] == "true"
    assert result["WHATSAPP_GATEWAY_ENABLED"] == "true"
    assert result["WHATSAPP_DEV_SEND_ENABLED"] == "true"
    assert result["WHATSAPP_REPORT_SEND_ENABLED"] == "true"
    assert result["WHATSAPP_V2_REPORT_DELIVERY_ENABLED"] == "false"
    assert result["INFINITE_V2_FINANCIAL_DISTRIBUTION_ENABLED"] == "false"


def test_legacy_operator_declines(launcher):
    result = launcher.configure({
        **BASE,
        "WHATSAPP_V2_ACCOUNT_MODE": "false",
    })

    assert_legacy_disabled(result)


def test_saved_v2_permissions_cannot_enable_delivery(
    launcher, monkeypatch
):
    fictional = secrets.token_hex(32)

    launcher.env_file.write_text(
        "\n".join([
            "INFINITE_REPORT_API_TOKEN=" + fictional,
            "INFINITE_API_BASE_URL=http://127.0.0.1:8000",
            "INFINITE_LOCAL_REPORTING_ENABLED=false",
            "WHATSAPP_V2_ACCOUNT_MODE=true",
            "WHATSAPP_V2_REPORT_DELIVERY_ENABLED=true",
            "INFINITE_V2_FINANCIAL_DISTRIBUTION_ENABLED=true",
        ]),
        encoding="utf-8",
    )

    monkeypatch.setenv(
        "WHATSAPP_V2_REPORT_DELIVERY_ENABLED", "true"
    )
    monkeypatch.setenv(
        "INFINITE_V2_FINANCIAL_DISTRIBUTION_ENABLED", "true"
    )

    result = launcher.load()

    assert result["WHATSAPP_V2_REPORT_DELIVERY_ENABLED"] == "false"
    assert result["INFINITE_V2_FINANCIAL_DISTRIBUTION_ENABLED"] == "false"


def test_session_token_generated_independently(
    launcher
):
    first = launcher.configure(BASE.copy())
    second = launcher.configure(BASE.copy())

    assert len(first["WHATSAPP_INTERNAL_API_TOKEN"]) >= 32

    assert (
        first["WHATSAPP_INTERNAL_API_TOKEN"]
        != second["WHATSAPP_INTERNAL_API_TOKEN"]
    )
