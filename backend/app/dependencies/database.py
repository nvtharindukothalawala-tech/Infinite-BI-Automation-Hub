"""Read-only SQLite connections for the REST API."""

import sqlite3

from contextlib import contextmanager

from src.database import DATABASE_PATH


@contextmanager
def read_only_database(database_path=DATABASE_PATH):

    path = database_path.resolve()

    if not path.is_file():
        raise FileNotFoundError(
            "Analytics database is unavailable."
        )

    uri = path.as_uri() + "?mode=ro"

    connection = sqlite3.connect(
        uri,
        uri=True,
        timeout=10,
    )

    connection.row_factory = sqlite3.Row

    try:

        connection.execute("PRAGMA query_only = ON")

        yield connection

    finally:

        connection.close()
