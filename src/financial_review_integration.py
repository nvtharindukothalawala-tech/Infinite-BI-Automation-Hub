"""Opt-in integration of provisional VAT-exclusive reports into the existing batch archive."""
from contextlib import closing
from datetime import date
from pathlib import Path
import json
import os
import tempfile

from src.database import file_hash, load_database, connect_database
from src.ingestion import load_sales
from src.cleaning import clean_sales
from src.daily_financial_metrics import build_financial_comparison, legacy_rows
from src.financial_report_review import CONFIG, TEMPLATE, build_rows, write_excel, write_png

REVIEW_NOTICE = "Financial review only - distribution prohibited."


def review_enabled():
    return os.getenv("INFINITE_FINANCIAL_REVIEW_ENABLED") == "true"


def require_sales_source(path):
    sales = clean_sales(load_sales(path))
    if sales.empty:
        raise ValueError("Financial review requires sales records.")
    return sales


def verify_replay(
    original, run_id, day, paths, *,
    historical_snapshot=None,
    archive_dir=None,
):
    """Read-only VAT-exclusive comparison to one live run."""
    paths = tuple(Path(p) for p in paths)
    row = original.execute(
        "SELECT sales_sha256, returns_sha256, mapping_sha256, sales_row_count, returns_row_count "
        "FROM pipeline_runs WHERE run_id = ?", (run_id,),
    ).fetchone()
    if row is None:
        raise ValueError("Original snapshot unavailable.")
    hashes = tuple(row[:3])
    if tuple(map(file_hash, paths)) != hashes:
        raise ValueError("Archived files do not match snapshot fingerprints.")
    require_sales_source(paths[0])
    with tempfile.TemporaryDirectory(prefix="ibv_batch_review_") as tmp:
        target = Path(tmp) / "review.db"
        loaded = load_database(database_path=target, sales_path=paths[0], returns_path=paths[1], mapping_path=paths[2])
        if (loaded["sales_rows"], loaded["returns_rows"]) != tuple(row[3:]):
            raise ValueError("Replay row counts differ from original snapshot.")
        new_run = loaded["run_id"]
        with closing(connect_database(target)) as replay:
            replay.execute("BEGIN")
            for table in ("fact_sales", "fact_returns"):
                if legacy_rows(original, run_id, table) != legacy_rows(replay, new_run, table):
                    raise ValueError("Legacy transaction replay differs from original snapshot.")
            if historical_snapshot is None:
                report = build_financial_comparison(
                    replay, new_run, day, paths[2]
                )
                report["yesterday_run_id"] = run_id

            else:
                from datetime import timedelta
                from src.daily_snapshot_registry import (
                    get_confirmed_snapshot,
                    verify_snapshot_archive,
                )

                if archive_dir is None:
                    raise ValueError(
                        "Historical archive directory is required."
                    )

                previous_day = (
                    date.fromisoformat(day) - timedelta(days=1)
                ).isoformat()

                confirmed = get_confirmed_snapshot(
                    original, previous_day, hashes[2]
                )

                verified = verify_snapshot_archive(
                    original,
                    previous_day,
                    confirmed["run_id"],
                    archive_dir,
                )

                if verified != historical_snapshot:
                    raise ValueError(
                        "Historical snapshot changed. Revalidate."
                    )

                if (
                    verified["archive_integrity_verified"] is not True
                    or verified["transaction_replay_verified"] is not True
                ):
                    raise ValueError(
                        "Historical archive verification failed."
                    )

                report = build_financial_comparison(
                    original,
                    run_id,
                    day,
                    paths[2],
                    yesterday_run_id=confirmed["run_id"],
                )
            if tuple(map(file_hash, paths)) != hashes:
                raise ValueError("Archived source changed during review generation.")
    report["run_id"] = run_id
    return report


def generate_batch_review(
    original, run_id, day, paths, output_dir, *,
    historical_snapshot=None,
    archive_dir=None,
    approved=False,
):
    day = date.fromisoformat(day).isoformat()
    output_dir = Path(output_dir)
    if not output_dir.is_dir() or any(output_dir.iterdir()):
        raise ValueError("Financial review requires a new empty batch report directory.")
    report = verify_replay(
        original, run_id, day, paths,
        historical_snapshot=historical_snapshot,
        archive_dir=archive_dir,
    )
    if approved:
        from src.financial_distribution import financial_generation_distribution_enabled
        from src.financial_report_review import warnings

        if not financial_generation_distribution_enabled():
            raise ValueError("Financial distribution permission is disabled.")

        if warnings(report):
            raise ValueError("Unresolved financial warnings prevent distribution.")

    config_digest = file_hash(CONFIG)
    template_digest = file_hash(TEMPLATE)
    config = json.loads(CONFIG.read_text(encoding="utf-8-sig"))
    rows = build_rows(report, config)
    stem = f"daily_update_{day}_run_{run_id}"
    formula, values, png = (output_dir / f"{stem}.xlsx", output_dir / f"{stem}_values.xlsx", output_dir / f"{stem}.png")
    write_excel(formula, report, rows, TEMPLATE, True, approved=approved)
    write_excel(values, report, rows, TEMPLATE, False, approved=approved)
    write_png(png, report, rows, approved=approved)
    if file_hash(CONFIG) != config_digest or file_hash(TEMPLATE) != template_digest:
        raise ValueError("Report configuration or template changed during generation.")
    return [formula, values, png]
