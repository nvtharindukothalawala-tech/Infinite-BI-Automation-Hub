CREATE TABLE IF NOT EXISTS daily_snapshot_registry (
    business_date TEXT PRIMARY KEY
        REFERENCES dim_date(date_id),

    run_id INTEGER NOT NULL
        REFERENCES pipeline_runs(run_id),

    sales_rows INTEGER NOT NULL
        CHECK (sales_rows > 0),

    returns_rows INTEGER NOT NULL
        CHECK (returns_rows >= 0),

    status TEXT NOT NULL
        DEFAULT 'PROVISIONAL'
        CHECK (
            status IN (
                'PROVISIONAL',
                'CONFIRMED_CLOSING'
            )
        ),

    mapping_sha256 TEXT NOT NULL,

    confirmed_at_utc TEXT,

    updated_at_utc TEXT NOT NULL,

    CHECK (
        (
            status = 'PROVISIONAL'
            AND confirmed_at_utc IS NULL
        )
        OR
        (
            status = 'CONFIRMED_CLOSING'
            AND confirmed_at_utc IS NOT NULL
        )
    )
);
