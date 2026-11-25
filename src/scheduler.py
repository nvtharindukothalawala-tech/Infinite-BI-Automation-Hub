"""Scheduler controller for incoming SOP dump processing."""

import argparse
import logging
import subprocess
import sys
import time

from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

from src.dump_detector import (
    scan_incoming,
    select_dump_pair,
    DumpDetectionError,
    INCOMING_DIR,
)

from src.batch_processor import LOCK_PATH

from src.batch_ready import (
    READY_FILENAME,
    BatchReadyError,
    validate_confirmation,
)

from src.report_metadata import LOCAL_TIMEZONE


ROOT = Path(__file__).resolve().parents[1]

LOG_DIR = ROOT / "logs"
LOG_PATH = LOG_DIR / "scheduler.log"

MINIMUM_FILE_AGE_SECONDS = 60


def configure_logging():

    LOG_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    logger = logging.getLogger("scheduler")
    logger.setLevel(logging.INFO)
    logger.propagate = False

    if not logger.handlers:

        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)s | %(message)s"
        )

        handler = RotatingFileHandler(
            LOG_PATH,
            maxBytes=5_000_000,
            backupCount=5,
            encoding="utf-8",
        )

        handler.setFormatter(formatter)

        console = logging.StreamHandler()

        console.setFormatter(formatter)

        logger.addHandler(handler)
        logger.addHandler(console)

    return logger


def get_report_date():

    return datetime.now(
        LOCAL_TIMEZONE
    ).date().isoformat()


def files_are_old_enough(
    paths,
    minimum_age=MINIMUM_FILE_AGE_SECONDS,
):

    now = time.time()

    return all(
        now - Path(path).stat().st_mtime
        >= minimum_age
        for path in paths
    )


def check_readiness(
    incoming_dir=INCOMING_DIR,
    lock_path=LOCK_PATH,
):

    if Path(lock_path).exists():

        return "LOCKED", None

    directory = Path(incoming_dir)

    directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    files = [
        path
        for path in directory.iterdir()
        if path.is_file()
        and path.suffix.lower() == ".xlsx"
        and not path.name.startswith("~$")
    ]

    if not files:

        return "EMPTY", None

    result = scan_incoming(directory)

    if result["unstable"]:

        return "WAITING_UNSTABLE", None

    if result["invalid"]:

        return "REVIEW_REQUIRED", None

    try:

        pair = select_dump_pair(result)

    except DumpDetectionError:

        return "WAITING_FOR_PAIR", None

    if not files_are_old_enough(pair):

        return "WAITING_FILE_AGE", None

    marker = directory / READY_FILENAME

    if not marker.is_file():

        return "WAITING_CONFIRMATION", None

    try:

        validate_confirmation(
            directory,
            pair,
            get_report_date(),
        )

    except BatchReadyError:

        return "INVALID_CONFIRMATION", None

    return "READY", pair


def run_scheduler(execute=False):

    logger = configure_logging()

    report_date = get_report_date()

    logger.info("SCHEDULER CHECK STARTED")
    logger.info("Report date: %s", report_date)
    logger.info("Timezone: Asia/Colombo")

    try:

        status, pair = check_readiness()

        logger.info(
            "Incoming status: %s",
            status,
        )

        if status != "READY":

            logger.info(
                "Batch execution: SKIPPED"
            )

            logger.info(
                "SCHEDULER CHECK COMPLETED"
            )

            return 0

        logger.info("Sales file: READY")
        logger.info("Returns file: READY")
        logger.info("Batch confirmation: VALID")
        logger.info("Confirmed file fingerprints: PASSED")

        if not execute:

            logger.info(
                "Dry run: no files processed"
            )

            logger.info(
                "SCHEDULER CHECK COMPLETED"
            )

            return 0

        command = [
            sys.executable,
            "-m",
            "src.batch_processor",
            "--date",
            report_date,
            "--require-confirmation",
        ]

        logger.info(
            "Starting batch processor"
        )

        result = subprocess.run(
            command,
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env={
                **__import__("os").environ,
                "PYTHONIOENCODING": "utf-8",
            },
            check=False,
        )

        if result.stdout:

            logger.info(
                "Batch output:\n%s",
                result.stdout.strip(),
            )

        if result.returncode != 0:

            logger.error(
                "Batch processor exit code: %s",
                result.returncode,
            )

            if result.stderr:

                logger.error(
                    "Batch error:\n%s",
                    result.stderr.strip(),
                )

            return 1

        logger.info(
            "Batch processing: SUCCESSFUL"
        )

        # Register the validated report and launch
        # a non-blocking readiness notification.
        try:

            from src.scheduler_delivery import process_delivery

            delivery_result = process_delivery(
                report_date=report_date,
                show=True,
            )

            logger.info(
                "Delivery key: %s",
                delivery_result["delivery_key"],
            )

            logger.info(
                "Delivery status: %s",
                delivery_result["delivery_status"],
            )

            logger.info(
                "Notification status: %s",
                delivery_result["notification_status"],
            )

        except Exception:

            logger.exception(
                "Delivery integration failed. "
                "Completed batch remains successful."
            )


        logger.info(
            "Review batch output for cleanup status"
        )

        logger.info(
            "SCHEDULER CHECK COMPLETED"
        )

        return 0

    except Exception:

        logger.exception(
            "SCHEDULER CHECK FAILED"
        )

        return 1


def main():

    parser = argparse.ArgumentParser(
        description="Check incoming SOP batches."
    )

    parser.add_argument(
        "--execute",
        action="store_true",
        help="Enable controlled batch execution.",
    )

    args = parser.parse_args()

    return run_scheduler(
        execute=args.execute
    )


if __name__ == "__main__":

    raise SystemExit(main())
