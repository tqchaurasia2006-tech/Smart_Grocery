"""Unit tests for Smart Grocery SQLite database engine, schema, and security.

Verifies strict foreign-key enforcement, atomic transaction rollback,
Decimal monetary integrity, password hashing, and baseline seed initialization.
"""

from decimal import Decimal
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from database.connection import DatabaseManager
from database.repository import (
    get_categories,
    get_dashboard_stats,
    get_setting,
    initialize_database,
    set_setting,
)
from database.schema import initialize_schema
from database.security import hash_password, verify_password


class TestDatabaseLayer(unittest.TestCase):
    """Test suite for SQLite schema and database manager."""

    def setUp(self) -> None:
        """Create a temporary on-disk SQLite database for each test to verify real I/O and WAL."""
        self.temp_file = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.temp_file.close()
        self.db_path = Path(self.temp_file.name)
        self.db_manager = DatabaseManager(db_path=self.db_path)
        initialize_database(self.db_manager)

    def tearDown(self) -> None:
        """Remove the temporary database and WAL artifacts."""
        for ext in ["", "-wal", "-shm"]:
            f = Path(str(self.db_path) + ext)
            if f.exists():
                try:
                    f.unlink()
                except OSError:
                    pass

    def test_foreign_key_pragmas_enabled(self) -> None:
        """Verify that foreign keys are strictly enforced on connections."""
        with self.db_manager.read_only() as conn:
            cursor = conn.cursor()
            cursor.execute("PRAGMA foreign_keys;")
            fk_status = cursor.fetchone()[0]
            self.assertEqual(fk_status, 1, "PRAGMA foreign_keys must be enabled (1).")

    def test_foreign_key_insert_restriction(self) -> None:
        """Verify that inserting a product with an invalid category_id fails."""
        with self.assertRaises(sqlite3.IntegrityError):
            with self.db_manager.transaction() as conn:
                conn.execute(
                    """
                    INSERT INTO products (name, category_id, barcode, purchase_price, selling_price, stock_quantity)
                    VALUES ('Ghost Product', 99999, '00000000', '10.00', '15.00', 10.0);
                    """
                )

    def test_foreign_key_delete_restrict(self) -> None:
        """Verify that deleting a category referenced by active products is restricted."""
        with self.db_manager.transaction() as conn:
            # 1. Create a category
            cursor = conn.cursor()
            cursor.execute("INSERT INTO categories (name) VALUES ('Test Category');")
            cat_id = cursor.lastrowid

            # 2. Attach a product to it
            cursor.execute(
                """
                INSERT INTO products (name, category_id, barcode, purchase_price, selling_price, stock_quantity)
                VALUES ('Test Milk', ?, 'TEST1234', '40.00', '50.00', 20.0);
                """,
                (cat_id,),
            )

        # 3. Attempt to delete the category: must fail due to ON DELETE RESTRICT
        with self.assertRaises(sqlite3.IntegrityError):
            with self.db_manager.transaction() as conn:
                conn.execute("DELETE FROM categories WHERE category_id = ?;", (cat_id,))

    def test_atomic_transaction_rollback(self) -> None:
        """Verify that any exception within transaction() rolls back all pending changes."""
        try:
            with self.db_manager.transaction() as conn:
                conn.execute("INSERT INTO categories (name) VALUES ('Rollback Category');")
                # Intentionally trigger an exception
                raise RuntimeError("Simulated transaction failure during write operation")
        except RuntimeError:
            pass

        # Verify category was NOT committed
        with self.db_manager.read_only() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM categories WHERE name = 'Rollback Category';")
            count = cursor.fetchone()[0]
            self.assertEqual(count, 0, "Uncommitted data must be rolled back on error.")

    def test_password_hashing_and_verification(self) -> None:
        """Verify PBKDF2 password hashing security and verification logic."""
        password = "SecureGroceryPassword#2026"
        hashed = hash_password(password)

        # Ensure hash is non-empty, salted, and not stored in plaintext
        self.assertNotEqual(password, hashed)
        self.assertTrue(hashed.startswith("pbkdf2_sha256$"))

        # Verify correct and incorrect password checks
        self.assertTrue(verify_password(password, hashed))
        self.assertFalse(verify_password("WrongPassword", hashed))
        self.assertFalse(verify_password("", hashed))

    def test_seed_initialization(self) -> None:
        """Verify that seed_database initializes default admin, categories, and settings."""
        with self.db_manager.read_only() as conn:
            cursor = conn.cursor()

            # Verify admin user exists and password verifies
            cursor.execute("SELECT username, password_hash, role FROM users WHERE username = 'admin';")
            admin_user = cursor.fetchone()
            self.assertIsNotNone(admin_user)
            self.assertEqual(admin_user["role"], "admin")
            self.assertTrue(verify_password("Admin@123", admin_user["password_hash"]))

            # Verify seeded categories
            categories = get_categories(conn)
            self.assertGreaterEqual(len(categories), 11)

            # Verify default settings
            store_name = get_setting(conn, "store_name")
            self.assertEqual(store_name, "Smart Grocery Store")

            currency = get_setting(conn, "currency_symbol")
            self.assertEqual(currency, "₹")

    def test_decimal_precision_and_dashboard_stats(self) -> None:
        """Verify exact Decimal arithmetic without floating-point distortion."""
        with self.db_manager.transaction() as conn:
            cursor = conn.cursor()
            # Retrieve admin user id and a category id
            cursor.execute("SELECT user_id FROM users LIMIT 1;")
            user_id = cursor.fetchone()[0]
            cursor.execute("SELECT category_id FROM categories LIMIT 1;")
            cat_id = cursor.fetchone()[0]

            # Insert sample product
            cursor.execute(
                """
                INSERT INTO products (name, category_id, barcode, purchase_price, selling_price, stock_quantity, min_stock)
                VALUES ('Basmati Rice 5kg', ?, '8901234567890', '420.50', '550.75', 3.0, 5.0);
                """,
                (cat_id,),
            )
            prod_id = cursor.lastrowid

            # Insert sample sale
            cursor.execute(
                """
                INSERT INTO sales (invoice_number, user_id, subtotal, discount, tax, total_amount, payment_method)
                VALUES ('INV-2026-0001', ?, '550.75', '0.00', '0.00', '550.75', 'cash');
                """,
                (user_id,),
            )
            sale_id = cursor.lastrowid

            # Insert sale item
            cursor.execute(
                """
                INSERT INTO sale_items (sale_id, product_id, product_name, quantity, unit_price, line_total)
                VALUES (?, ?, 'Basmati Rice 5kg', 1.0, '550.75', '550.75');
                """,
                (sale_id, prod_id),
            )

        with self.db_manager.read_only() as conn:
            stats = get_dashboard_stats(conn)
            self.assertEqual(stats["active_products"], 1)
            self.assertEqual(stats["low_stock_count"], 1)  # Stock 3.0 <= min_stock 5.0
            self.assertEqual(stats["today_transactions"], 1)
            self.assertEqual(stats["today_sales_total"], Decimal("550.75"))
            self.assertIsInstance(stats["today_sales_total"], Decimal)


if __name__ == "__main__":
    unittest.main()
