"""Unit and integration tests for SettingsService and DatabaseBackupService in Smart Grocery.

Verifies store profile updates, PBKDF2 password changes, online atomic SQLite backups,
integrity verification, and safe disaster-recovery restoration.
"""

from decimal import Decimal
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from database.backup_service import DatabaseBackupService
from database.connection import DatabaseManager
from database.repository import get_setting, initialize_database
from database.security import verify_password
from modules.settings_service import SettingsService, StoreProfile


class TestSettingsAndBackup(unittest.TestCase):
    """Test suite for settings persistence, password hashing, and backup recovery."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.base_dir = Path(self.temp_dir.name)

        self.db_path = self.base_dir / "test_smart_grocery.db"
        self.backups_dir = self.base_dir / "backups"
        self.backups_dir.mkdir(parents=True, exist_ok=True)

        self.db_manager = DatabaseManager(self.db_path)
        initialize_database(self.db_manager)

        self.settings_service = SettingsService(self.db_manager)
        self.backup_service = DatabaseBackupService(self.db_manager, backups_dir=self.backups_dir)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_store_profile_read_and_update(self) -> None:
        """Verify store settings reading, validation, and atomic updates."""
        profile = self.settings_service.get_store_profile()
        self.assertEqual(profile.store_name, "Smart Grocery Store")
        self.assertEqual(profile.currency_symbol, "₹")

        # Update store profile
        updated_profile = StoreProfile(
            store_name="Metro Supermarket",
            store_address="Sector 18, Commercial Hub",
            store_phone="+91 99999 88888",
            store_gstin="07AAAAA0000A1Z5",
            currency_symbol="$",
            tax_rate_percent=Decimal("5.0"),
            scanner_suffix="TAB",
            low_stock_threshold=Decimal("10.0"),
            invoice_footer="Visit our online store at metro.example.com",
        )
        self.settings_service.update_store_profile(updated_profile)

        # Re-fetch and verify
        reloaded = self.settings_service.get_store_profile()
        self.assertEqual(reloaded.store_name, "Metro Supermarket")
        self.assertEqual(reloaded.store_address, "Sector 18, Commercial Hub")
        self.assertEqual(reloaded.store_phone, "+91 99999 88888")
        self.assertEqual(reloaded.store_gstin, "07AAAAA0000A1Z5")
        self.assertEqual(reloaded.currency_symbol, "$")
        self.assertEqual(reloaded.tax_rate_percent, Decimal("5.0"))
        self.assertEqual(reloaded.scanner_suffix, "TAB")
        self.assertEqual(reloaded.low_stock_threshold, Decimal("10.0"))
        self.assertEqual(reloaded.invoice_footer, "Visit our online store at metro.example.com")

    def test_store_profile_validation_errors(self) -> None:
        """Verify validation prevents invalid profile data."""
        # Empty name
        with self.assertRaises(ValueError):
            self.settings_service.update_store_profile(
                StoreProfile(
                    store_name="",
                    store_address="",
                    store_phone="",
                    store_gstin="",
                    currency_symbol="₹",
                    tax_rate_percent=Decimal("0.0"),
                    scanner_suffix="ENTER",
                    low_stock_threshold=Decimal("5.0"),
                    invoice_footer="",
                )
            )

        # Negative tax
        with self.assertRaises(ValueError):
            self.settings_service.update_store_profile(
                StoreProfile(
                    store_name="Valid Store",
                    store_address="",
                    store_phone="",
                    store_gstin="",
                    currency_symbol="₹",
                    tax_rate_percent=Decimal("-5.0"),
                    scanner_suffix="ENTER",
                    low_stock_threshold=Decimal("5.0"),
                    invoice_footer="",
                )
            )

    def test_admin_password_change_flow(self) -> None:
        """Verify PBKDF2 password updates, complexity validation, and verification."""
        admin = self.settings_service.get_admin_user()
        self.assertIsNotNone(admin)
        self.assertEqual(admin["username"], "admin")

        # 1. Reject incorrect current password
        ok, msg = self.settings_service.change_admin_password(
            old_password="WrongPassword999",
            new_password="NewSecurePassword@123",
            confirm_password="NewSecurePassword@123",
        )
        self.assertFalse(ok)
        self.assertIn("incorrect", msg.lower())

        # 2. Reject mismatched confirmation
        ok, msg = self.settings_service.change_admin_password(
            old_password="Admin@123",
            new_password="NewSecurePassword@123",
            confirm_password="DifferentConfirmation@123",
        )
        self.assertFalse(ok)
        self.assertIn("match", msg.lower())

        # 3. Reject short password (< 6 chars)
        ok, msg = self.settings_service.change_admin_password(
            old_password="Admin@123",
            new_password="123",
            confirm_password="123",
        )
        self.assertFalse(ok)
        self.assertIn("at least 6 characters", msg.lower())

        # 4. Success with valid credentials (default password is Admin@123)
        ok, msg = self.settings_service.change_admin_password(
            old_password="Admin@123",
            new_password="NewAdminPassword#2026",
            confirm_password="NewAdminPassword#2026",
            full_name="Chief Store Manager",
        )
        self.assertTrue(ok)

        # Verify new password works in database
        with self.db_manager.read_only() as conn:
            cur = conn.cursor()
            cur.execute("SELECT password_hash, full_name FROM users WHERE username = 'admin';")
            row = cur.fetchone()
            self.assertTrue(verify_password("NewAdminPassword#2026", row["password_hash"]))
            self.assertFalse(verify_password("Admin@123", row["password_hash"]))
            self.assertEqual(row["full_name"], "Chief Store Manager")

    def test_online_database_backup_and_verify(self) -> None:
        """Verify creation of atomic online backup archive and integrity check."""
        backup_path = self.backup_service.create_backup()
        self.assertTrue(backup_path.exists())
        self.assertGreater(backup_path.stat().st_size, 0)

        # Verify integrity
        is_valid, msg = self.backup_service.verify_backup(backup_path)
        self.assertTrue(is_valid)
        self.assertIn("integrity verified", msg.lower())

        # Verify listed in backups
        backups = self.backup_service.list_backups()
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0]["filename"], backup_path.name)
        self.assertTrue(backups[0]["is_valid"])

    def test_database_disaster_recovery_restore(self) -> None:
        """Verify complete restore flow: backup, database mutation, restoration, and state verification."""
        # 1. Update store name to "Original Name" and create baseline backup
        with self.db_manager.transaction() as conn:
            conn.execute("UPDATE app_settings SET value = 'Original Store Name' WHERE key = 'store_name';")

        baseline_backup = self.backup_service.create_backup()
        self.assertTrue(baseline_backup.exists())

        # 2. Mutate active database to simulate corruption or unwanted state change
        with self.db_manager.transaction() as conn:
            conn.execute("UPDATE app_settings SET value = 'Mutated Unwanted Name' WHERE key = 'store_name';")
            # Insert a temporary category
            conn.execute("INSERT INTO categories (name, description) VALUES ('Temporary Cat', 'To be restored away');")

        # Verify active database has mutated state
        with self.db_manager.read_only() as conn:
            cur = conn.cursor()
            cur.execute("SELECT value FROM app_settings WHERE key = 'store_name';")
            self.assertEqual(cur.fetchone()[0], "Mutated Unwanted Name")

        # 3. Perform Disaster Recovery Restoration from baseline backup
        ok, msg = self.backup_service.restore_backup(baseline_backup)
        self.assertTrue(ok)
        self.assertIn("successfully", msg.lower())

        # 4. Verify restored active database contains the restored original state!
        with self.db_manager.read_only() as conn:
            cur = conn.cursor()
            cur.execute("SELECT value FROM app_settings WHERE key = 'store_name';")
            self.assertEqual(cur.fetchone()[0], "Original Store Name")

            # Temporary category should no longer exist
            cur.execute("SELECT COUNT(*) FROM categories WHERE name = 'Temporary Cat';")
            self.assertEqual(cur.fetchone()[0], 0)

        # 5. Verify safety pre-restore backup was automatically created in backups dir
        backups = self.backup_service.list_backups()
        safety_snapshots = [b for b in backups if b["is_safety_snapshot"]]
        self.assertGreaterEqual(len(safety_snapshots), 1)


if __name__ == "__main__":
    unittest.main()
