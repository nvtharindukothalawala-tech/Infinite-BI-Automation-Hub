"""Silent Windows desktop launcher for Infinite BI."""

import argparse
import ctypes
import json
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

    # WhatsApp live testing requires explicit runtime opt-in.
    # Saved configuration cannot enable these flags by default.
    for key in (
        "WHATSAPP_GATEWAY_ENABLED",
        "WHATSAPP_DEV_SEND_ENABLED",
        "WHATSAPP_DASHBOARD_TEST_SEND_ENABLED",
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
    if listeners(BACKEND_PORT) or listeners(FRONTEND_PORT):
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

        if set(records) != {"backend", "frontend"}:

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
        ) or not healthy(FRONTEND_URL):

            raise RuntimeError(
                "Existing application is not healthy."
            )

        webbrowser.open(FRONTEND_URL.rstrip("/") + "/imports")

        log("Existing launcher-owned application reused")

        return

    for path in (
        NODE,
        NEXT,
        ENV_FILE,
        FRONTEND / ".next/BUILD_ID",
    ):

        if not path.is_file():

            raise RuntimeError(
                f"Required file missing: {path.name}"
            )

    for port in (BACKEND_PORT, FRONTEND_PORT):

        if listeners(port):

            raise RuntimeError(
                f"Port {port} is occupied by an existing service. "
                "The launcher will not stop it."
            )

    environment = load_environment()

    # Use the console Python executable as the server
    # child process, while keeping its window hidden.

    python = Path(sys.executable).with_name("python.exe")

    try:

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

                # Stop frontend before backend.
                for name in ("frontend", "backend"):

                    if name not in records:
                        continue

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
