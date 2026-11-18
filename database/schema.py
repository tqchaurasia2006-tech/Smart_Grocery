"""SQLite database schema definitions and migration logic for Smart Grocery.

Enforces relational integrity, foreign key references with ON DELETE RESTRICT,
unalterable historical sale item snapshots, check constraints, and performance indexes.
"""

import sqlite3

CREATE_TABLES_SQL = """
-- 1. Users & Authentication
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('admin', 'cashier')),
    is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- 2. Product Categories
CREATE TABLE IF NOT EXISTS categories (
    category_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL COLLATE NOCASE,
    description TEXT,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- 3. Products Catalogue & Real-Time Stock
CREATE TABLE IF NOT EXISTS products (
    product_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL COLLATE NOCASE,
    category_id INTEGER NOT NULL REFERENCES categories(category_id) ON DELETE RESTRICT,
    barcode TEXT UNIQUE,
    purchase_price TEXT NOT NULL,
    selling_price TEXT NOT NULL,
    unit TEXT NOT NULL DEFAULT 'pcs',
    stock_quantity REAL NOT NULL DEFAULT 0.0 CHECK(stock_quantity >= 0.0),
    min_stock REAL NOT NULL DEFAULT 5.0 CHECK(min_stock >= 0.0),
    is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    expiry_date TEXT
);

-- 4. Completed Sales Transactions
CREATE TABLE IF NOT EXISTS sales (
    sale_id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_number TEXT UNIQUE NOT NULL,
    user_id INTEGER NOT NULL REFERENCES users(user_id) ON DELETE RESTRICT,
    customer_name TEXT,
    customer_phone TEXT,
    subtotal TEXT NOT NULL,
    discount TEXT NOT NULL DEFAULT '0.00',
    tax TEXT NOT NULL DEFAULT '0.00',
    total_amount TEXT NOT NULL,
    payment_method TEXT NOT NULL CHECK(payment_method IN ('cash', 'upi', 'card', 'split')),
    notes TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- 5. Individual Items per Sale (Immutable Price & Name Snapshots)
CREATE TABLE IF NOT EXISTS sale_items (
    sale_item_id INTEGER PRIMARY KEY AUTOINCREMENT,
    sale_id INTEGER NOT NULL REFERENCES sales(sale_id) ON DELETE RESTRICT,
    product_id INTEGER NOT NULL REFERENCES products(product_id) ON DELETE RESTRICT,
    product_name TEXT NOT NULL,
    quantity REAL NOT NULL CHECK(quantity > 0.0),
    unit_price TEXT NOT NULL,
    line_total TEXT NOT NULL
);

-- 6. Auditable Stock Movement Journal
CREATE TABLE IF NOT EXISTS stock_movements (
    movement_id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL REFERENCES products(product_id) ON DELETE RESTRICT,
    movement_type TEXT NOT NULL CHECK(movement_type IN ('initial', 'sale', 'purchase', 'adjustment', 'return')),
    quantity_delta REAL NOT NULL,
    previous_stock REAL NOT NULL,
    new_stock REAL NOT NULL,
    reason TEXT,
    reference_id TEXT,
    user_id INTEGER REFERENCES users(user_id) ON DELETE SET NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- 7. Application Configuration & Store Preferences
CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    description TEXT,
    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- Performance & Lookup Indexes
CREATE INDEX IF NOT EXISTS idx_products_barcode ON products(barcode);
CREATE INDEX IF NOT EXISTS idx_products_category ON products(category_id);
CREATE INDEX IF NOT EXISTS idx_products_active ON products(is_active);
CREATE INDEX IF NOT EXISTS idx_sales_invoice ON sales(invoice_number);
CREATE INDEX IF NOT EXISTS idx_sales_created ON sales(created_at);
CREATE INDEX IF NOT EXISTS idx_sale_items_sale ON sale_items(sale_id);
CREATE INDEX IF NOT EXISTS idx_sale_items_product ON sale_items(product_id);
CREATE INDEX IF NOT EXISTS idx_stock_movements_product ON stock_movements(product_id);
CREATE INDEX IF NOT EXISTS idx_stock_movements_created ON stock_movements(created_at);
"""


def initialize_schema(conn: sqlite3.Connection) -> None:
    """Create all required database tables and indexes if they do not exist."""
    conn.executescript(CREATE_TABLES_SQL)

    # Lightweight schema migration for existing databases: ensure expiry_date column exists
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(products);")
    columns = [row[1] for row in cursor.fetchall()]
    if "expiry_date" not in columns:
        cursor.execute("ALTER TABLE products ADD COLUMN expiry_date TEXT;")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_products_expiry ON products(expiry_date);")
