"""SQLite database connection and lifecycle management for Smart Grocery.

Ensures strict foreign-key enforcement, write-ahead logging (WAL),
atomic transaction context managers, and path resolution in standard
Windows application data directories.
"""

from contextlib import contextmanager
import os
from pathlib import Path
import sqlite3
from typing import Generator


def get_default_db_path() -> Path:
    """Resolve the default SQLite database path in Windows %LOCALAPPDATA%."""
    # Allow overriding via environment variable (useful for testing and custom setups)
    env_path = os.environ.get("SMART_GROCERY_DB_PATH")
    if env_path:
        path = Path(env_path)
    else:
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            base_dir = Path(local_app_data) / "SmartGrocery"
        else:
            base_dir = Path.home() / ".smart_grocery"
        path = base_dir / "smart_grocery.db"

    # Ensure parent directory exists
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


class DatabaseManager:
    """Manages SQLite connections, pragmas, and atomic transaction boundaries."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        if db_path is None:
            self.db_path = get_default_db_path()
            self.is_uri = False
        elif isinstance(db_path, str) and (db_path.startswith("file:") or "?mode=memory" in db_path):
            self.db_path = db_path
            self.is_uri = True
        else:
            self.db_path = Path(db_path)
            self.is_uri = False

    def get_connection(self) -> sqlite3.Connection:
        """Create and configure a fresh SQLite connection with strict pragmas."""
        conn = sqlite3.connect(
            str(self.db_path),
            timeout=10.0,
            detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES,
            uri=self.is_uri,
        )
        conn.row_factory = sqlite3.Row

        # Mandatory engineering rule: Enable foreign keys on EVERY connection
        conn.execute("PRAGMA foreign_keys = ON;")

        # Optimize performance & crash resilience for desktop POS (skip for purely in-memory URIs)
        if not self.is_uri and str(self.db_path) != ":memory:":
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("PRAGMA synchronous = NORMAL;")
        conn.execute("PRAGMA busy_timeout = 5000;")

        return conn

    @contextmanager
    def transaction(self) -> Generator[sqlite3.Connection, None, None]:
        """Context manager providing an atomic database transaction.

        Commits changes if no exception occurs; rolls back completely on any error.
        """
        conn = self.get_connection()
        try:
            conn.execute("BEGIN IMMEDIATE;")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    @contextmanager
    def read_only(self) -> Generator[sqlite3.Connection, None, None]:
        """Context manager for read queries."""
        conn = self.get_connection()
        try:
            yield conn
        finally:
            conn.close()
