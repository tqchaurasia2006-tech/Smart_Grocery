"""High-level repository and query helper functions for Smart Grocery.

Provides structured queries for dashboard overview metrics, store settings,
and catalog metadata while maintaining clean separation of concerns.
"""

from decimal import Decimal
import sqlite3
from typing import Any

from database.connection import DatabaseManager
from database.schema import initialize_schema
from database.seed import seed_database


def initialize_database(db_manager: DatabaseManager) -> None:
    """Initialize schema and seed initial baseline data in an atomic transaction."""
    with db_manager.transaction() as conn:
        initialize_schema(conn)
        seed_database(conn)


def get_setting(conn: sqlite3.Connection, key: str, default: str = "") -> str:
    """Retrieve an application setting value by key."""
    cursor = conn.cursor()
    cursor.execute("SELECT value FROM app_settings WHERE key = ?;", (key,))
    row = cursor.fetchone()
    return row["value"] if row else default


def set_setting(conn: sqlite3.Connection, key: str, value: str, description: str = "") -> None:
    """Update or insert an application setting."""
    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT INTO app_settings (key, value, description, updated_at)
        VALUES (?, ?, ?, datetime('now', 'localtime'))
        ON CONFLICT(key) DO UPDATE SET
            value = excluded.value,
            description = CASE WHEN excluded.description != '' THEN excluded.description ELSE app_settings.description END,
            updated_at = datetime('now', 'localtime');
        """,
        (key, value, description),
    )


def get_dashboard_stats(conn: sqlite3.Connection) -> dict[str, Any]:
    """Retrieve live statistics for the dashboard cards.

    Uses exact Decimal conversion for monetary aggregates.
    """
    cursor = conn.cursor()

    # Active products count
    cursor.execute("SELECT COUNT(*) FROM products WHERE is_active = 1;")
    active_products = cursor.fetchone()[0]

    # Active categories count
    cursor.execute("SELECT COUNT(*) FROM categories WHERE is_active = 1;")
    active_categories = cursor.fetchone()[0]

    # Low stock products count
    cursor.execute(
        """
        SELECT COUNT(*) FROM products
        WHERE is_active = 1 AND stock_quantity <= min_stock;
        """
    )
    low_stock_count = cursor.fetchone()[0]

    # Today's sales count
    cursor.execute(
        """
        SELECT COUNT(*)
        FROM sales
        WHERE date(created_at) = date('now', 'localtime');
        """
    )
    today_transactions = cursor.fetchone()[0]

    # Calculate exact decimal sum for today
    cursor.execute(
        """
        SELECT total_amount FROM sales
        WHERE date(created_at) = date('now', 'localtime');
        """
    )
    today_total = Decimal("0.00")
    for row in cursor.fetchall():
        try:
            today_total += Decimal(row["total_amount"])
        except Exception:
            pass

    # This week's sales (last 7 days inclusive)
    cursor.execute(
        """
        SELECT COUNT(*), total_amount FROM sales
        WHERE date(created_at) >= date('now', '-6 days', 'localtime');
        """
    )
    cursor.execute(
        """
        SELECT total_amount FROM sales
        WHERE date(created_at) >= date('now', '-6 days', 'localtime');
        """
    )
    week_rows = cursor.fetchall()
    this_week_transactions = len(week_rows)
    this_week_total = Decimal("0.00")
    for row in week_rows:
        try:
            this_week_total += Decimal(row["total_amount"])
        except Exception:
            pass

    # This month's sales (current calendar month)
    cursor.execute(
        """
        SELECT total_amount FROM sales
        WHERE strftime('%Y-%m', created_at) = strftime('%Y-%m', 'now', 'localtime');
        """
    )
    month_rows = cursor.fetchall()
    this_month_transactions = len(month_rows)
    this_month_total = Decimal("0.00")
    for row in month_rows:
        try:
            this_month_total += Decimal(row["total_amount"])
        except Exception:
            pass

    currency_symbol = get_setting(conn, "currency_symbol", "₹")

    return {
        "active_products": active_products,
        "active_categories": active_categories,
        "low_stock_count": low_stock_count,
        "today_transactions": today_transactions,
        "today_sales_total": today_total,
        "this_week_transactions": this_week_transactions,
        "this_week_sales_total": this_week_total,
        "this_month_transactions": this_month_transactions,
        "this_month_sales_total": this_month_total,
        "currency_symbol": currency_symbol,
    }


def get_recent_sales(conn: sqlite3.Connection, limit: int = 8) -> list[dict[str, Any]]:
    """Retrieve the most recent completed sales transactions for dashboard display."""
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT 
            s.sale_id,
            s.invoice_number,
            s.created_at,
            s.customer_name,
            s.payment_method,
            s.total_amount,
            (SELECT COUNT(*) FROM sale_items si WHERE si.sale_id = s.sale_id) AS item_count
        FROM sales s
        ORDER BY s.sale_id DESC
        LIMIT ?;
        """,
        (limit,),
    )
    results = []
    for row in cursor.fetchall():
        results.append({
            "sale_id": row["sale_id"],
            "invoice_number": row["invoice_number"],
            "created_at": row["created_at"],
            "customer_name": row["customer_name"] or "Walk-in Customer",
            "payment_method": row["payment_method"],
            "total_amount": Decimal(row["total_amount"]),
            "item_count": row["item_count"] or 0,
        })
    return results


def get_dashboard_daily_trend(conn: sqlite3.Connection, days: int = 7) -> list[dict[str, Any]]:
    """Retrieve consecutive daily revenue totals for the dashboard trend chart."""
    from datetime import date, timedelta
    cursor = conn.cursor()

    today = date.today()
    start_date = today - timedelta(days=days - 1)

    cursor.execute(
        """
        SELECT date(created_at) as sale_date, SUM(CAST(total_amount AS REAL)) as daily_revenue, COUNT(*) as orders
        FROM sales
        WHERE date(created_at) >= date(?)
        GROUP BY date(created_at);
        """,
        (start_date.isoformat(),),
    )
    indexed_data = {row["sale_date"]: (Decimal(str(row["daily_revenue"] or 0.0)), row["orders"]) for row in cursor.fetchall()}

    trend = []
    for i in range(days):
        current_day = start_date + timedelta(days=i)
        day_str = current_day.isoformat()
        rev, orders = indexed_data.get(day_str, (Decimal("0.00"), 0))
        trend.append({
            "date": day_str,
            "label": current_day.strftime("%a (%d)"),
            "revenue": rev,
            "orders": orders,
        })
    return trend


def get_categories(conn: sqlite3.Connection, active_only: bool = True) -> list[sqlite3.Row]:
    """Retrieve all categories."""
    cursor = conn.cursor()
    query = "SELECT * FROM categories"
    if active_only:
        query += " WHERE is_active = 1"
    query += " ORDER BY name ASC;"
    cursor.execute(query)
    return cursor.fetchall()
