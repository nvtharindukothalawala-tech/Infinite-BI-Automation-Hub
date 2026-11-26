"""Start the local FastAPI backend with shared environment credentials."""

import os
import subprocess
import sys

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

ENV_FILE = ROOT / "frontend" / ".env.local"


def load_token():

    if not ENV_FILE.is_file():

        raise RuntimeError(
            "Frontend environment configuration missing."
        )

    for line in ENV_FILE.read_text(
        encoding="utf-8-sig"
    ).splitlines():

        key, separator, value = line.partition("=")

        if (
            separator
            and key.strip() == "INFINITE_REPORT_API_TOKEN"
        ):

            token = value.strip()

            if len(token) >= 32:

                return token

    raise RuntimeError(
        "Valid API token configuration missing."
    )


def main():

    token = load_token()

    environment = os.environ.copy()

    environment["INFINITE_REPORT_API_TOKEN"] = token

    print("Starting local FastAPI backend.")
    print("API address: http://127.0.0.1:8000")
    print("Private API credentials loaded.")
    print("Distribution remains disabled.")

    return subprocess.call(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "backend.app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            "8000",
        ],
        cwd=ROOT,
        env=environment,
    )


if __name__ == "__main__":

    raise SystemExit(main())
