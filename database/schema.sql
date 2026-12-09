PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS pipeline_runs (
    run_id INTEGER PRIMARY KEY,
    sales_sha256 TEXT NOT NULL
        CHECK(length(sales_sha256) = 64),
    returns_sha256 TEXT NOT NULL
        CHECK(length(returns_sha256) = 64),
    mapping_sha256 TEXT NOT NULL
        CHECK(length(mapping_sha256) = 64),
    loaded_at_utc TEXT NOT NULL,
    sales_row_count INTEGER NOT NULL
        CHECK(sales_row_count >= 0),
    returns_row_count INTEGER NOT NULL
        CHECK(returns_row_count >= 0),
    UNIQUE (
        sales_sha256,
        returns_sha256,
        mapping_sha256
    )
);

CREATE TABLE IF NOT EXISTS dim_reporting_entity (
    entity_id INTEGER PRIMARY KEY,
    entity_name TEXT NOT NULL,
    sector TEXT NOT NULL,
    segment TEXT NOT NULL,
    UNIQUE (entity_name, sector, segment)
);

CREATE TABLE IF NOT EXISTS dim_date (
    date_id TEXT PRIMARY KEY NOT NULL,
    year INTEGER NOT NULL,
    month INTEGER NOT NULL
        CHECK(month BETWEEN 1 AND 12),
    day INTEGER NOT NULL
        CHECK(day BETWEEN 1 AND 31)
);

CREATE TABLE IF NOT EXISTS fact_sales (
    sales_line_id INTEGER PRIMARY KEY,
    run_id INTEGER NOT NULL
        REFERENCES pipeline_runs(run_id),
    source_line_no INTEGER NOT NULL
        CHECK(source_line_no > 0),
    entity_id INTEGER NOT NULL
        REFERENCES dim_reporting_entity(entity_id),
    date_id TEXT NOT NULL
        REFERENCES dim_date(date_id),
    bill_no TEXT NOT NULL,
    transaction_at TEXT NOT NULL,
    source_location TEXT NOT NULL,
    product TEXT NOT NULL,
    sales_channel TEXT,
    payment_method TEXT,
    sold_qty REAL NOT NULL,
    sales_amount_cents INTEGER NOT NULL,
    cost_amount_cents INTEGER NOT NULL,
    vat_amount_cents INTEGER,
    sales_including_vat_cents INTEGER,
    UNIQUE (run_id, source_line_no)
);

CREATE TABLE IF NOT EXISTS fact_returns (
    return_line_id INTEGER PRIMARY KEY,
    run_id INTEGER NOT NULL
        REFERENCES pipeline_runs(run_id),
    source_line_no INTEGER NOT NULL
        CHECK(source_line_no > 0),
    entity_id INTEGER NOT NULL
        REFERENCES dim_reporting_entity(entity_id),
    date_id TEXT NOT NULL
        REFERENCES dim_date(date_id),
    bill_no TEXT NOT NULL,
    return_code TEXT NOT NULL,
    created_at TEXT NOT NULL,
    source_warehouse TEXT NOT NULL,
    product TEXT NOT NULL,
    return_qty REAL NOT NULL,
    return_amount_cents INTEGER NOT NULL,
    cost_amount_cents INTEGER NOT NULL,
    UNIQUE (run_id, source_line_no)
);

CREATE INDEX IF NOT EXISTS idx_sales_reporting
ON fact_sales(run_id, date_id, entity_id);

CREATE INDEX IF NOT EXISTS idx_returns_reporting
ON fact_returns(run_id, date_id, entity_id);
