"""Silent Windows desktop launcher for Infinite BI."""

import argparse
import ctypes
import json
import hashlib
import secrets
import re
import os
import subprocess
import sys
import time
import webbrowser

from pathlib import Path
from urllib.request import urlopen
from contextlib import contextmanager

import psutil


ROOT = Path(__file__).resolve().parents[1]

FRONTEND = ROOT / "frontend"

RUNTIME = ROOT / "data/runtime"

LOGS = ROOT / "data/logs/launcher"

STATE_FILE = RUNTIME / "processes.json"

LAUNCHER_LOCK = RUNTIME / "launcher.lock"

BATCH_LOCK = ROOT / "data/batch_processing.lock"

NODE = Path("C:/Program Files/nodejs/node.exe")

NEXT = FRONTEND / "node_modules/next/dist/bin/next"

ENV_FILE = FRONTEND / ".env.local"

BACKEND_PORT = 8000

FRONTEND_PORT = 3000
WHATSAPP_PORT = 3100
WHATSAPP_URL = "http://127.0.0.1:3100"
WHATSAPP_DIR = ROOT / "whatsapp-service"
WHATSAPP_BOOTSTRAP = WHATSAPP_DIR / "start-local.js"


def whatsapp_config_path():
    workspace = hashlib.sha256(os.path.normcase(str(ROOT.resolve())).encode()).hexdigest()[:16]
    return Path(os.environ["LOCALAPPDATA"]) / "InfiniteBI" / workspace / "whatsapp.json"


def configure_whatsapp_environment(environment):
    """Use a single local destination configuration for all three processes."""
    path = whatsapp_config_path()
    config = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    report_id = config.get("report_group_id", "")
    test_id = config.get("test_group_id", "")
    valid = lambda value: isinstance(value, str) and bool(re.fullmatch(r"[0-9]+(?:-[0-9]+)?@g\.us", value))
    if (report_id and not valid(report_id)) or (test_id and not valid(test_id)) or (report_id and report_id == test_id):
        raise RuntimeError("Invalid local WhatsApp destination configuration.")
    mode = environment.get("WHATSAPP_V2_ACCOUNT_MODE", "false")
    if mode not in ("true", "false"):
        raise RuntimeError("Invalid WhatsApp account mode.")

    # Runtime approval must never be inherited from saved settings.
    environment["WHATSAPP_V2_REPORT_DELIVERY_ENABLED"] = "false"
    environment["INFINITE_V2_FINANCIAL_DISTRIBUTION_ENABLED"] = "false"

    if mode == "true":
        # V2 uses an explicitly provisioned local Chrome executable.
        environment["PUPPETEER_SKIP_DOWNLOAD"] = "true"

        environment.update({
            "INFINITE_FINANCIAL_DISTRIBUTION_ENABLED": "false",
            "WHATSAPP_GATEWAY_ENABLED": "false",
            "WHATSAPP_DEV_SEND_ENABLED": "false",
            "WHATSAPP_REPORT_SEND_ENABLED": "false",
            "WHATSAPP_DASHBOARD_TEST_SEND_ENABLED": "false",
        })

        enabled = False
        if (
            environment.get("INFINITE_LOCAL_REPORTING_ENABLED") == "true"
            and environment.get("INFINITE_TRUSTED_WORKSTATION_MODE") == "true"
            and environment.get("INFINITE_RUNTIME_PROFILE", "local") == "local"
        ):
            enabled = ctypes.windll.user32.MessageBoxW(
                None,
                "Enable manual V2 WhatsApp report delivery for this session?\n\n"
                "Choose Yes only if authorized by the company. "
                "Every report still requires manual source and recipient approval. "
                "Choose No for connection-only mode. No report is sent automatically.",
                "Infinite BI - V2 WhatsApp delivery",
                0x24 | 0x100,
            ) == 6

        environment.update({
            "WHATSAPP_ALLOWED_TEST_GROUPS": test_id,
            "WHATSAPP_ALLOWED_REPORT_GROUPS": report_id,
            "WHATSAPP_INTERNAL_API_TOKEN": secrets.token_hex(32),
            "WHATSAPP_SERVICE_URL": WHATSAPP_URL,
            "WHATSAPP_VISIBLE_BROWSER": "true",
            "WHATSAPP_TEST_REPORT_ONLY": "false",
            "WHATSAPP_V2_REPORT_DELIVERY_ENABLED":
                "true" if enabled else "false",
            "INFINITE_V2_FINANCIAL_DISTRIBUTION_ENABLED":
                "true" if enabled and environment.get(
                    "INFINITE_FINANCIAL_REVIEW_ENABLED"
                ) == "true" else "false",
        })
        return environment

    # Existing legacy operator approval flow.
    enabled = False
    if report_id and environment.get("INFINITE_LOCAL_REPORTING_ENABLED") == "true" and environment.get("INFINITE_TRUSTED_WORKSTATION_MODE") == "true":
        enabled = ctypes.windll.user32.MessageBoxW(
            None,
            "Enable manual PNG delivery to the configured PARTNERS group for this session?\n\n"
            "Choose Yes only if the company has approved all recipients for internal report sharing. "
            "Choose No for connection-only mode. No report is sent automatically.",
            "Infinite BI - WhatsApp delivery", 0x24 | 0x100,
        ) == 6
    # Financial distribution follows the existing
    # explicit operator approval for this session.
    environment["INFINITE_FINANCIAL_DISTRIBUTION_ENABLED"] = (
        "true"
        if enabled and environment.get(
            "INFINITE_FINANCIAL_REVIEW_ENABLED"
        ) == "true"
        else "false"
    )

    environment.update({
        "WHATSAPP_ALLOWED_TEST_GROUPS": test_id,
        "WHATSAPP_ALLOWED_REPORT_GROUPS": report_id,
        "WHATSAPP_INTERNAL_API_TOKEN": secrets.token_hex(32),
        "WHATSAPP_SERVICE_URL": WHATSAPP_URL,
        "WHATSAPP_VISIBLE_BROWSER": "true",
        "WHATSAPP_GATEWAY_ENABLED": "true" if enabled else "false",
        "WHATSAPP_DEV_SEND_ENABLED": "true" if enabled else "false",
        "WHATSAPP_REPORT_SEND_ENABLED": "true" if enabled else "false",
        "WHATSAPP_DASHBOARD_TEST_SEND_ENABLED": "false",
        "WHATSAPP_TEST_REPORT_ONLY": "false",
    })
    return environment

BACKEND_URL = f"http://127.0.0.1:{BACKEND_PORT}"

FRONTEND_URL = f"http://127.0.0.1:{FRONTEND_PORT}"


def notify(message, error=False):

    ctypes.windll.user32.MessageBoxW(
        None,
        str(message),
        "Infinite BI & Automation Hub",
        0x10 if error else 0x40,
    )


def log(message):

    LOGS.mkdir(parents=True, exist_ok=True)

    with (LOGS / "launcher.log").open(
        "a", encoding="utf-8"
    ) as file:

        stamp = time.strftime("%Y-%m-%d %H:%M:%S")

        file.write(f"{stamp} | {message}\n")


@contextmanager
def launcher_lock():

    RUNTIME.mkdir(parents=True, exist_ok=True)

    try:

        handle = LAUNCHER_LOCK.open("x")

    except FileExistsError:

        raise RuntimeError(
            "Another launcher operation is active, "
            "or a previous launcher lock requires review."
        ) from None

    try:

        with handle:
            handle.write(str(os.getpid()))

        yield

    finally:

        LAUNCHER_LOCK.unlink(missing_ok=True)


def load_environment():

    settings = dict(
        line.split("=", 1)
        for line in ENV_FILE.read_text(
            encoding="utf-8-sig"
        ).splitlines()
        if "=" in line and not line.startswith("#")
    )

    token = settings.get(
        "INFINITE_REPORT_API_TOKEN", ""
    )

    if len(token) < 32:

        raise RuntimeError(
            "Valid API configuration unavailable."
        )

    if settings.get("INFINITE_API_BASE_URL") != BACKEND_URL:

        raise RuntimeError(
            "Unexpected backend configuration."
        )

    environment = os.environ.copy()

    environment.update(settings)

    # V2 delivery requires fresh launcher operator approval.
    environment["WHATSAPP_V2_REPORT_DELIVERY_ENABLED"] = "false"
    environment["INFINITE_V2_FINANCIAL_DISTRIBUTION_ENABLED"] = "false"

    # Financial distribution requires explicit runtime opt-in.
    environment["INFINITE_FINANCIAL_DISTRIBUTION_ENABLED"] = (
        "true"
        if os.environ.get(
            "INFINITE_FINANCIAL_DISTRIBUTION_ENABLED"
        ) == "true"
        else "false"
    )

    # Both services must receive the same explicit runtime destinations/token.
    for key in ("WHATSAPP_ALLOWED_TEST_GROUPS", "WHATSAPP_ALLOWED_REPORT_GROUPS", "WHATSAPP_INTERNAL_API_TOKEN"):
        if key in os.environ:
            environment[key] = os.environ[key]

    # WhatsApp live testing requires explicit runtime opt-in.
    # Saved configuration cannot enable these flags by default.
    for key in (
        "WHATSAPP_GATEWAY_ENABLED",
        "WHATSAPP_DEV_SEND_ENABLED",
        "WHATSAPP_DASHBOARD_TEST_SEND_ENABLED",
        "WHATSAPP_REPORT_SEND_ENABLED",
    ):
        environment[key] = (
            "true"
            if os.environ.get(key) == "true"
            else "false"
        )

    # Enable imports only through explicit local configuration.

    enabled = (
        settings.get("INFINITE_LOCAL_REPORTING_ENABLED")
        == "true"
    )

    if enabled:

        required = {
            "INFINITE_IMPORT_DEV_TOKEN": 32,
            "INFINITE_IMPORT_OPERATOR_CODE": 12,
            "INFINITE_OPERATOR_SESSION_SECRET": 32,
        }

        for key, minimum in required.items():

            if len(settings.get(key, "")) < minimum:

                raise RuntimeError(
                    f"Required security configuration missing: {key}"
                )

        if settings["INFINITE_IMPORT_DEV_TOKEN"] != token:

            raise RuntimeError("Import API token mismatch.")

    flag = "true" if enabled else "false"

    for key in (
        "INFINITE_IMPORT_DEV_ENABLED",
        "INFINITE_IMPORT_CONFIRM_ENABLED",
        "INFINITE_IMPORT_EXECUTION_ENABLED",
        "INFINITE_IMPORT_UI_EXECUTION_ENABLED",
    ):

        environment[key] = flag

    return environment


def listeners(port):

    return {
        item.pid
        for item in psutil.net_connections(kind="tcp")
        if item.status == psutil.CONN_LISTEN
        and item.laddr.port == port
    }


def owned_process(record):

    try:

        process = psutil.Process(record["pid"])

        if abs(
            process.create_time()
            - record["created"]
        ) > 0.01:

            return None

        return process

    except (
        psutil.NoSuchProcess,
        psutil.AccessDenied,
    ):

        return None



def owns_listener(record):

    parent = owned_process(record)

    if parent is None:
        return False

    try:

        owned_pids = {parent.pid}

        owned_pids.update(
            child.pid
            for child in parent.children(recursive=True)
            if child.create_time() >= parent.create_time()
        )

        active = listeners(record["port"])

        return (
            bool(active)
            and active.issubset(owned_pids)
        )

    except (psutil.NoSuchProcess, psutil.AccessDenied):

        return False


def read_state():

    if not STATE_FILE.exists():

        return {}

    state = json.loads(
        STATE_FILE.read_text(encoding="utf-8")
    )

    if state.get("workspace") != str(ROOT):

        raise RuntimeError(
            "Launcher state belongs to another workspace."
        )

    return state.get("processes", {})


def save_state(processes):

    temporary = STATE_FILE.with_suffix(".tmp")

    temporary.write_text(
        json.dumps(
            {
                "workspace": str(ROOT),
                "processes": processes,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    os.replace(temporary, STATE_FILE)


def healthy(url, backend=False):

    try:

        with urlopen(url, timeout=5) as response:

            if response.status != 200:
                return False

            content = response.read()

        if url == WHATSAPP_URL + "/health":
            data = json.loads(content)
            # HTTP readiness is distinct from WhatsApp authentication.
            # QR login or initialization must not block report generation.
            return data.get("success") is True and data.get("service") == "Infinite BI WhatsApp Service"

        if backend:

            data = json.loads(content)

            return (
                data.get("status") == "healthy"
                and data.get("service")
                == "Infinite BI & Automation Hub"
                and data.get("distribution_enabled") is False
                and data.get("batch_execution_enabled") is False
            )

        return b"Infinite BI" in content

    except Exception:

        return False


def wait_ready(name, url, record, backend=False):

    deadline = time.monotonic() + 90

    while time.monotonic() < deadline:

        process = owned_process(record)

        if process is None:

            raise RuntimeError(
                f"{name} stopped unexpectedly. "
                "Review background logs."
            )

        port = record["port"]

        if (
            owns_listener(record)
            and healthy(url, backend)
        ):

            log(f"{name}: ready")

            return

        time.sleep(2)

    raise RuntimeError(
        f"{name} startup could not be verified."
    )


def launch(name, command, directory, port, environment):

    if listeners(port):

        raise RuntimeError(
            f"Port {port} is already occupied."
        )

    logfile = LOGS / f"{name}.log"

    with logfile.open("ab") as output:

        process = subprocess.Popen(
            command,
            cwd=directory,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )

    identity = psutil.Process(process.pid)

    record = {
        "pid": process.pid,
        "created": identity.create_time(),
        "port": port,
    }

    log(f"{name} started: PID {process.pid}")

    return record



def stop_owned(record):

    parent = owned_process(record)

    if parent is None:

        if psutil.pid_exists(record["pid"]):

            raise RuntimeError(
                "Process identity cannot be verified."
            )

        return

    children = parent.children(recursive=True)

    targets = list(reversed(children)) + [parent]

    for process in targets:

        try:

            if process.is_running():
                process.terminate()

        except psutil.NoSuchProcess:
            continue

    _, alive = psutil.wait_procs(
        targets,
        timeout=15,
    )

    if alive:

        raise RuntimeError(
            "Owned processes remain active. "
            "Manual review required."
        )

    if listeners(record["port"]):

        raise RuntimeError(
            "Server port remains occupied."
        )



def recover_stale_state(records):

    if not records:
        return {}

    # Never recover automatically while processing.
    if BATCH_LOCK.exists():
        return records

    # Never remove records while server ports are occupied.
    if listeners(BACKEND_PORT) or listeners(FRONTEND_PORT) or listeners(WHATSAPP_PORT):
        return records

    for record in records.values():

        # Preserve state if an owned process is alive.
        if owned_process(record) is not None:
            return records

        # Preserve state if process identity is uncertain.
        if psutil.pid_exists(record["pid"]):
            return records

    # Preserve the old records for troubleshooting.
    backup = RUNTIME / (
        "processes.stale."
        + str(time.time_ns())
        + ".json"
    )

    os.replace(STATE_FILE, backup)

    log("Stale process state safely archived")

    return {}


def start():

    LOGS.mkdir(parents=True, exist_ok=True)

    records = recover_stale_state(read_state())

    if records:

        if set(records) != {"backend", "frontend", "whatsapp"}:

            raise RuntimeError(
                "Incomplete launcher state. Review or stop it first."
            )

        for name, record in records.items():

            process = owned_process(record)

            if (
                process is None
                or not owns_listener(record)
            ):

                raise RuntimeError(
                    f"Existing {name} ownership cannot be verified."
                )

        if not healthy(
            BACKEND_URL + "/api/health", True
        ) or not healthy(FRONTEND_URL) or not healthy(WHATSAPP_URL + "/health"):

            raise RuntimeError(
                "Existing application is not healthy."
            )

        webbrowser.open(FRONTEND_URL.rstrip("/") + "/imports")

        log("Existing launcher-owned application reused")

        return

    for path in (
        NODE,
        NEXT,
        WHATSAPP_BOOTSTRAP,
        ENV_FILE,
        FRONTEND / ".next/BUILD_ID",
    ):

        if not path.is_file():

            raise RuntimeError(
                f"Required file missing: {path.name}"
            )

    for port in (BACKEND_PORT, FRONTEND_PORT, WHATSAPP_PORT):

        if listeners(port):

            raise RuntimeError(
                f"Port {port} is occupied by an existing service. "
                "The launcher will not stop it."
            )

    environment = configure_whatsapp_environment(load_environment())
    stop_marker = RUNTIME / ("whatsapp-stop-" + secrets.token_hex(16))
    environment["INFINITE_WHATSAPP_STOP_FILE"] = str(stop_marker)


    # Use the console Python executable as the server
    # child process, while keeping its window hidden.

    python = Path(sys.executable).with_name("python.exe")

    try:

        records["whatsapp"] = launch(
            "whatsapp", [str(NODE), str(WHATSAPP_BOOTSTRAP)],
            WHATSAPP_DIR, WHATSAPP_PORT, environment,
        )
        records["whatsapp"]["stop_marker"] = stop_marker.name
        save_state(records)
        wait_ready("WhatsApp HTTP service", WHATSAPP_URL + "/health", records["whatsapp"])

        records["backend"] = launch(
            "backend",
            [
                str(python),
                "-m", "uvicorn",
                "backend.app.main:app",
                "--host", "127.0.0.1",
                "--port", str(BACKEND_PORT),
            ],
            ROOT,
            BACKEND_PORT,
            environment,
        )

        save_state(records)

        wait_ready(
            "Backend",
            BACKEND_URL + "/api/health",
            records["backend"],
            True,
        )

        records["frontend"] = launch(
            "frontend",
            [
                str(NODE),
                str(NEXT),
                "start",
                "--hostname", "127.0.0.1",
                "--port", str(FRONTEND_PORT),
            ],
            FRONTEND,
            FRONTEND_PORT,
            environment,
        )

        save_state(records)

        wait_ready(
            "Frontend",
            FRONTEND_URL,
            records["frontend"],
        )

    except Exception:

        log("Startup incomplete. Preserving process state.")

        raise

    log("Silent startup completed")

    webbrowser.open(FRONTEND_URL.rstrip("/") + "/imports")



def stop_whatsapp(record):
    """Signal the owned Node process to close Chrome without logging out."""
    parent = owned_process(record)
    if parent is None:
        if psutil.pid_exists(record["pid"]) or listeners(WHATSAPP_PORT):
            raise RuntimeError("WhatsApp process ownership cannot be verified.")
        return
    name = record.get("stop_marker", "")
    if not isinstance(name, str) or not re.fullmatch(r"whatsapp-stop-[a-f0-9]{32}", name):
        raise RuntimeError("WhatsApp shutdown marker is unavailable.")
    marker = RUNTIME / name
    marker.touch(exist_ok=True)
    try:
        exit_code = parent.wait(timeout=60)
    except psutil.TimeoutExpired:
        raise RuntimeError("WhatsApp is still stopping. Review whatsapp.log; no forced shutdown performed.") from None
    if exit_code != 0:
        raise RuntimeError("WhatsApp shutdown success could not be verified. Review whatsapp.log.")
    if listeners(WHATSAPP_PORT):
        raise RuntimeError("WhatsApp port is still occupied.")
    marker.unlink(missing_ok=True)


def stop():

    # Import the same exclusive lock used by report execution.
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))

    from src.processing_lock import (
        processing_lock,
        ProcessingLockError,
    )

    try:

        with processing_lock(BATCH_LOCK):

            records = read_state()

            if records:

                # Let WhatsApp finish any active delivery before stopping API servers.
                for name in ("whatsapp", "frontend", "backend"):

                    if name not in records:
                        continue

                    if name == "whatsapp":
                        stop_whatsapp(records[name])
                    else:
                        stop_owned(records[name])

                    del records[name]

                    save_state(records)

                    log(f"{name}: stopped")

                STATE_FILE.unlink(missing_ok=True)

                message = (
                    "Infinite BI has been stopped successfully."
                )

            else:

                message = (
                    "No launcher-owned application is running."
                )

    except ProcessingLockError:

        raise RuntimeError(
            "Report processing is active or requires review. "
            "Shutdown blocked. "
            "Please complete the reporting operation first."
        ) from None

    notify(message)


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "action",
        choices=["start", "stop"],
    )

    args = parser.parse_args()

    try:

        with launcher_lock():

            if args.action == "start":

                start()

            else:

                stop()

    except Exception as error:

        log(
            f"Launcher operation failed: "
            f"{type(error).__name__}"
        )

        notify(str(error), error=True)

        return 1

    return 0


if __name__ == "__main__":

    raise SystemExit(main())
