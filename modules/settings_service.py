"""Application Settings and Store Configuration Service for Smart Grocery.

Manages store profile metadata, tax rules, currency symbols, receipt footer messages,
and secure administrator credentials with PBKDF2 hashing.
"""

from dataclasses import dataclass
from decimal import Decimal
import sqlite3
from typing import Any

from database.connection import DatabaseManager
from database.repository import get_setting, set_setting
from database.security import hash_password, verify_password


@dataclass
class StoreProfile:
    """Store profile and billing preferences configuration."""
    store_name: str
    store_address: str
    store_phone: str
    store_gstin: str
    currency_symbol: str
    tax_rate_percent: Decimal
    scanner_suffix: str
    low_stock_threshold: Decimal
    invoice_footer: str


class SettingsService:
    """Manages application settings, hardware parameters, and user credentials."""

    def __init__(self, db_manager: DatabaseManager) -> None:
        self.db_manager = db_manager

    def get_store_profile(self) -> StoreProfile:
        """Fetch all store configuration parameters from app_settings."""
        with self.db_manager.read_only() as conn:
            return StoreProfile(
                store_name=get_setting(conn, "store_name", "Smart Grocery Store"),
                store_address=get_setting(conn, "store_address", "101 Main Retail Avenue, City Center"),
                store_phone=get_setting(conn, "store_phone", "+91 98765 43210"),
                store_gstin=get_setting(conn, "store_gstin", ""),
                currency_symbol=get_setting(conn, "currency_symbol", "₹"),
                tax_rate_percent=Decimal(get_setting(conn, "tax_rate_percent", "0.0")),
                scanner_suffix=get_setting(conn, "scanner_suffix", "ENTER"),
                low_stock_threshold=Decimal(get_setting(conn, "low_stock_default_threshold", "5.0")),
                invoice_footer=get_setting(
                    conn,
                    "invoice_footer",
                    "Thank you for shopping with Smart Grocery! Please visit again.",
                ),
            )

    def update_store_profile(self, profile: StoreProfile) -> None:
        """Validate and atomically persist updated store profile settings."""
        if not profile.store_name.strip():
            raise ValueError("Store Name cannot be empty.")

        if profile.tax_rate_percent < Decimal("0.0"):
            raise ValueError("Tax rate cannot be negative.")

        if profile.low_stock_threshold < Decimal("0.0"):
            raise ValueError("Low stock threshold cannot be negative.")

        with self.db_manager.transaction() as conn:
            set_setting(conn, "store_name", profile.store_name.strip(), "Trading shop name printed on invoices")
            set_setting(conn, "store_address", profile.store_address.strip(), "Store street address")
            set_setting(conn, "store_phone", profile.store_phone.strip(), "Store contact telephone number")
            set_setting(conn, "store_gstin", profile.store_gstin.strip(), "Optional GSTIN / Tax Identification Number")
            set_setting(conn, "currency_symbol", profile.currency_symbol.strip(), "Display currency symbol for prices and bills")
            set_setting(conn, "tax_rate_percent", str(profile.tax_rate_percent), "Default standard tax rate in percentage")
            set_setting(conn, "scanner_suffix", profile.scanner_suffix.strip().upper(), "Barcode scanner end-of-scan terminator key")
            set_setting(conn, "low_stock_default_threshold", str(profile.low_stock_threshold), "Default minimum stock threshold for alerts")
            set_setting(conn, "invoice_footer", profile.invoice_footer.strip(), "Receipt footer message")

    def get_admin_user(self) -> dict[str, Any] | None:
        """Fetch primary administrator user account details."""
        with self.db_manager.read_only() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT user_id, username, full_name, role, is_active, created_at
                FROM users
                WHERE role = 'admin' AND is_active = 1
                ORDER BY user_id ASC
                LIMIT 1;
                """
            )
            row = cur.fetchone()
            if not row:
                return None
            return {
                "user_id": row["user_id"],
                "username": row["username"],
                "full_name": row["full_name"],
                "role": row["role"],
                "is_active": bool(row["is_active"]),
                "created_at": row["created_at"],
            }

    def change_admin_password(
        self,
        old_password: str,
        new_password: str,
        confirm_password: str,
        full_name: str | None = None,
    ) -> tuple[bool, str]:
        """Verify existing password and safely update administrator credentials with PBKDF2 hash."""
        if not new_password or len(new_password) < 6:
            return False, "New password must be at least 6 characters long."

        if new_password != confirm_password:
            return False, "New password and confirmation do not match."

        with self.db_manager.transaction() as conn:
            cur = conn.cursor()
            cur.execute("SELECT user_id, password_hash FROM users WHERE role = 'admin' LIMIT 1;")
            row = cur.fetchone()
            if not row:
                return False, "Administrator user account not found in database."

            user_id = row["user_id"]
            current_hash = row["password_hash"]

            # Verify existing password
            if not verify_password(old_password, current_hash):
                return False, "Current administrator password is incorrect."

            # Compute new PBKDF2-HMAC-SHA256 hash with secure random salt
            new_hash = hash_password(new_password)

            if full_name and full_name.strip():
                cur.execute(
                    "UPDATE users SET password_hash = ?, full_name = ?, updated_at = datetime('now', 'localtime') WHERE user_id = ?;",
                    (new_hash, full_name.strip(), user_id),
                )
            else:
                cur.execute(
                    "UPDATE users SET password_hash = ?, updated_at = datetime('now', 'localtime') WHERE user_id = ?;",
                    (new_hash, user_id),
                )

        return True, "Administrator password successfully updated."

    def is_first_time_setup(self) -> bool:
        """Check if application has been initialized with a custom owner account."""
        with self.db_manager.read_only() as conn:
            # Check if setup flag is completed
            flag = get_setting(conn, "initial_setup_completed", "0")
            if flag == "1":
                return False

            # Check if any user other than default admin exists
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM users WHERE is_active = 1;")
            count = cur.fetchone()[0]
            return count == 0

    def authenticate_user(self, username: str, password: str) -> dict[str, Any] | None:
        """Authenticate user credentials using PBKDF2 hash verification."""
        clean_user = username.strip()
        if not clean_user or not password:
            return None

        with self.db_manager.read_only() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT user_id, username, password_hash, full_name, role, is_active
                FROM users
                WHERE lower(username) = lower(?) AND is_active = 1
                LIMIT 1;
                """,
                (clean_user,),
            )
            row = cur.fetchone()
            if not row:
                return None

            if verify_password(password, row["password_hash"]):
                return {
                    "user_id": row["user_id"],
                    "username": row["username"],
                    "full_name": row["full_name"],
                    "role": row["role"],
                }
            return None

    def register_owner_account(
        self,
        username: str,
        password: str,
        confirm_password: str,
        full_name: str,
        store_name: str = "",
    ) -> tuple[bool, str]:
        """Create or update primary owner account during initial offline setup."""
        clean_user = username.strip()
        clean_name = full_name.strip()
        clean_store = store_name.strip()

        if not clean_user:
            return False, "Username cannot be empty."

        if not clean_name:
            return False, "Full Name cannot be empty."

        if not password or len(password) < 6:
            return False, "Password must be at least 6 characters long."

        if password != confirm_password:
            return False, "Password and confirmation do not match."

        new_hash = hash_password(password)

        with self.db_manager.transaction() as conn:
            cur = conn.cursor()

            # Check if any admin exists
            cur.execute("SELECT user_id FROM users WHERE role = 'admin' LIMIT 1;")
            existing = cur.fetchone()

            if existing:
                cur.execute(
                    """
                    UPDATE users
                    SET username = ?, password_hash = ?, full_name = ?, is_active = 1,
                        updated_at = datetime('now', 'localtime')
                    WHERE user_id = ?;
                    """,
                    (clean_user, new_hash, clean_name, existing["user_id"]),
                )
            else:
                cur.execute(
                    """
                    INSERT INTO users (username, password_hash, full_name, role, is_active)
                    VALUES (?, ?, ?, 'admin', 1);
                    """,
                    (clean_user, new_hash, clean_name),
                )

            # Update store name if provided
            if clean_store:
                set_setting(conn, "store_name", clean_store, "Trading shop name printed on invoices")

            # Mark setup as completed
            set_setting(conn, "initial_setup_completed", "1", "Flag indicating initial account setup has completed")

        return True, "Store owner account successfully created."
