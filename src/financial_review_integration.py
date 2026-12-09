"""Opt-in integration of provisional VAT-inclusive reports into the existing batch archive."""
from contextlib import closing
from datetime import date
from pathlib import Path
import json
import os
import tempfile

from src.database import file_hash, load_database, connect_database
from src.ingestion import EXCLUDED_SALES_COLUMNS, load_sales_with_vat
from src.cleaning import clean_sales
from src.daily_financial_metrics import build_financial_comparison, legacy_rows
from src.financial_report_review import CONFIG, TEMPLATE, build_rows, write_excel, write_png

REVIEW_NOTICE = "Financial review only - distribution prohibited."


def review_enabled():
    return os.getenv("INFINITE_FINANCIAL_REVIEW_ENABLED") == "true"


def require_vat_source(path):
    sales = clean_sales(load_sales_with_vat(path))
    if sales.empty or not set(EXCLUDED_SALES_COLUMNS).issubset(sales.columns):
        raise ValueError("Financial review requires both VAT columns and sales records.")
    return sales


def verify_replay(original, run_id, day, paths):
    """Read-only comparison to one live run. Replay handles pre-upgrade NULL VAT."""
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
    require_vat_source(paths[0])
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
            query = ("SELECT vat_amount_cents, sales_including_vat_cents FROM fact_sales "
                     "WHERE run_id=? ORDER BY source_line_no")
            stored = [tuple(v) for v in original.execute(query, (run_id,))]
            expected = [tuple(v) for v in replay.execute(query, (new_run,))]
            if stored != expected and not all(v == (None, None) for v in stored):
                raise ValueError("Stored VAT differs from verified replay.")
            report = build_financial_comparison(replay, new_run, day, paths[2])
            if tuple(map(file_hash, paths)) != hashes:
                raise ValueError("Archived source changed during review generation.")
    report["run_id"] = run_id
    return report


def generate_batch_review(original, run_id, day, paths, output_dir):
    day = date.fromisoformat(day).isoformat()
    output_dir = Path(output_dir)
    if not output_dir.is_dir() or any(output_dir.iterdir()):
        raise ValueError("Financial review requires a new empty batch report directory.")
    report = verify_replay(original, run_id, day, paths)
    config_digest = file_hash(CONFIG)
    template_digest = file_hash(TEMPLATE)
    config = json.loads(CONFIG.read_text(encoding="utf-8-sig"))
    rows = build_rows(report, config)
    stem = f"daily_update_{day}_run_{run_id}"
    formula, values, png = (output_dir / f"{stem}.xlsx", output_dir / f"{stem}_values.xlsx", output_dir / f"{stem}.png")
    write_excel(formula, report, rows, TEMPLATE, True)
    write_excel(values, report, rows, TEMPLATE, False)
    write_png(png, report, rows)
    if file_hash(CONFIG) != config_digest or file_hash(TEMPLATE) != template_digest:
        raise ValueError("Report configuration or template changed during generation.")
    return [formula, values, png]
