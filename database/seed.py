"""Default seed data initialization for Smart Grocery.

Populates the default administrator account, common grocery categories,
and store application settings upon first system initialization.
"""

import sqlite3
from database.security import hash_password

INITIAL_CATEGORIES = [
    ("Dairy & Eggs", "Milk, butter, cheese, paneer, and eggs"),
    ("Grains, Rice & Flour", "Basmati rice, wheat flour (atta), pulses, and millets"),
    ("Pulses & Lentils", "Toor dal, moong dal, chana dal, and beans"),
    ("Edible Oils & Ghee", "Mustard oil, sunflower oil, refined oil, and pure desi ghee"),
    ("Spices & Seasonings", "Turmeric, chili powder, cumin, whole garam masala, and salt"),
    ("Packaged Foods & Snacks", "Biscuits, noodles, chips, pasta, and ready-to-eat mixes"),
    ("Beverages & Tea/Coffee", "Tea leaves, coffee powder, juices, and soft drinks"),
    ("Personal Care & Hygiene", "Soaps, shampoos, toothpaste, and skin care products"),
    ("Cleaning & Household", "Detergents, dishwash bars, surface cleaners, and paper products"),
    ("Fresh Produce", "Fresh fruits, vegetables, and greens"),
    ("Bakery & Confectionery", "Bread, buns, cookies, cakes, and chocolates"),
]

DEFAULT_SETTINGS = [
    ("store_name", "Smart Grocery Store", "Trading shop name printed on invoices"),
    ("store_address", "101 Main Retail Avenue, City Center", "Store street address"),
    ("store_phone", "+91 98765 43210", "Store contact telephone number"),
    ("store_gstin", "", "Optional GSTIN / Tax Identification Number"),
    ("currency_symbol", "₹", "Display currency symbol for prices and bills"),
    ("tax_rate_percent", "0.0", "Default standard tax rate in percentage"),
    ("scanner_suffix", "ENTER", "Barcode scanner end-of-scan terminator key"),
    ("low_stock_default_threshold", "5.0", "Default minimum stock threshold for alerts"),
    ("invoice_footer", "Thank you for shopping with Smart Grocery! Please visit again.", "Receipt footer message"),
]


def seed_database(conn: sqlite3.Connection) -> None:
    """Seed initial records if tables are currently empty."""
    cursor = conn.cursor()

    # 1. Seed initial admin user if no users exist
    cursor.execute("SELECT COUNT(*) FROM users;")
    user_count = cursor.fetchone()[0]
    if user_count == 0:
        default_admin_hash = hash_password("Admin@123")
        cursor.execute(
            """
            INSERT INTO users (username, password_hash, full_name, role, is_active)
            VALUES (?, ?, ?, 'admin', 1);
            """,
            ("admin", default_admin_hash, "Store Owner / Administrator"),
        )

    # 2. Seed initial categories if none exist
    cursor.execute("SELECT COUNT(*) FROM categories;")
    cat_count = cursor.fetchone()[0]
    if cat_count == 0:
        cursor.executemany(
            """
            INSERT INTO categories (name, description, is_active)
            VALUES (?, ?, 1);
            """,
            INITIAL_CATEGORIES,
        )

    # 3. Seed application settings if missing
    for key, value, desc in DEFAULT_SETTINGS:
        cursor.execute(
            """
            INSERT OR IGNORE INTO app_settings (key, value, description)
            VALUES (?, ?, ?);
            """,
            (key, value, desc),
        )
