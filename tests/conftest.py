"""
Session-wide pytest configuration.
Ensures the baseline SQLite rules schema and seed rows exist atomically across
all pytest-xdist workers on fresh checkouts and cloud CI runners.
"""

import os
import sqlite3
import pytest
from filelock import FileLock


def _is_db_migrated(db_path: str) -> bool:
    if not os.path.exists(db_path):
        return False
    conn = None
    try:
        conn = sqlite3.connect(db_path)
        row = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='ref_contacts'"
        ).fetchone()
        return row is not None
    except sqlite3.Error:
        return False
    finally:
        if conn is not None:
            conn.close()


@pytest.fixture(scope="session", autouse=True)
def _bootstrap_rules_db_schema():
    from sr6core.rules.db import DEFAULT_DB_PATH, RulesDB

    db_path = os.environ.get("SR6_RULES_DB_PATH") or DEFAULT_DB_PATH
    if _is_db_migrated(db_path):
        return
    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    with FileLock(f"{db_path}.init.lock", timeout=30):
        if not _is_db_migrated(db_path):
            db = RulesDB(db_path=db_path)
            db.conn.close()
