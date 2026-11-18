"""Database layer for Smart Grocery.

Contains SQLite database connection management, schema initialization,
migrations, and data access repositories.
"""

from database.connection import DatabaseManager, get_default_db_path
from database.repository import (
    get_categories,
    get_dashboard_stats,
    get_setting,
    initialize_database,
    set_setting,
)
from database.schema import initialize_schema
from database.security import hash_password, verify_password
from database.seed import seed_database

__all__ = [
    "DatabaseManager",
    "get_default_db_path",
    "initialize_database",
    "initialize_schema",
    "seed_database",
    "get_dashboard_stats",
    "get_setting",
    "set_setting",
    "get_categories",
    "hash_password",
    "verify_password",
]
