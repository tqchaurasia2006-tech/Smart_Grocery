"""Inventory and stock movement auditing business logic for Smart Grocery.

Enforces stock non-negativity invariants, auditable journal tracking,
incoming stock receiving, manual physical count adjustments, and valuation queries.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
import sqlite3
from typing import Any

from database.connection import DatabaseManager
from modules.product_service import ValidationError


@dataclass
class InventoryItem:
    product_id: int
    name: str
    category_id: int
    category_name: str
    barcode: str | None
    stock_quantity: Decimal
    min_stock: Decimal
    unit: str
    purchase_price: Decimal
    selling_price: Decimal
    is_active: bool
    expiry_date: str | None = None

    @property
    def stock_status(self) -> str:
        """Return stock status code: 'out_of_stock', 'low_stock', or 'healthy'."""
        if self.stock_quantity <= Decimal("0.00"):
            return "out_of_stock"
        if self.stock_quantity <= self.min_stock:
            return "low_stock"
        return "healthy"

    @property
    def status_label(self) -> str:
        """Return formatted human-readable status badge text."""
        if self.stock_quantity <= Decimal("0.00"):
            return "Out of Stock"
        if self.stock_quantity <= self.min_stock:
            return "Low Stock Alert"
        return "Healthy"

    @property
    def cost_valuation(self) -> Decimal:
        """Total inventory asset value at cost price."""
        return (self.stock_quantity * self.purchase_price).quantize(Decimal("0.01"))

    @property
    def retail_valuation(self) -> Decimal:
        """Total inventory potential value at retail selling price."""
        return (self.stock_quantity * self.selling_price).quantize(Decimal("0.01"))

    @property
    def days_until_expiry(self) -> int | None:
        """Calculate remaining days until product expiry using the current calendar date."""
        if not self.expiry_date or not str(self.expiry_date).strip():
            return None
        try:
            exp = date.fromisoformat(str(self.expiry_date).strip()[:10])
            today = date.today()
            return (exp - today).days
        except (ValueError, TypeError):
            return None

    @property
    def expiry_status(self) -> str | None:
        """Return one of the four expiry status classifications:

        - 'Expired': Expiry date has already passed (days < 0).
        - 'Expires Today': Expiry date is today (days == 0).
        - 'Expiring Soon': Expiry is within the next 7 days (1 <= days <= 7).
        - 'Upcoming': Expiry is more than 7 days away (days > 7).
        """
        days = self.days_until_expiry
        if days is None:
            return None
        if days < 0:
            return "Expired"
        if days == 0:
            return "Expires Today"
        if days <= 7:
            return "Expiring Soon"
        return "Upcoming"

    @property
    def expiry_display_text(self) -> str:
        """Human-readable display text showing remaining days and status."""
        days = self.days_until_expiry
        if days is None or not self.expiry_date:
            return "—"
        if days < 0:
            return f"Expired ({abs(days)}d ago)"
        if days == 0:
            return "Expires Today (0d)"
        if days <= 7:
            return f"Expiring Soon ({days}d)"
        return f"Upcoming ({days}d)"

    @property
    def expiry_color(self) -> str:
        """HEX color code indicating visual urgency of expiry."""
        status = self.expiry_status
        if status == "Expired":
            return "#DC2626"
        if status == "Expires Today":
            return "#EA580C"
        if status == "Expiring Soon":
            return "#D97706"
        if status == "Upcoming":
            return "#059669"
        return "#94A3B8"


@dataclass
class StockMovement:
    movement_id: int
    product_id: int
    product_name: str
    category_name: str
    movement_type: str
    quantity_delta: Decimal
    previous_stock: Decimal
    new_stock: Decimal
    reason: str
    reference_id: str
    user_id: int | None
    created_at: str


class InventoryService:
    """Manages stock level changes, supplier receipts, and movement audit logs."""

    def __init__(self, db_manager: DatabaseManager) -> None:
        self.db_manager = db_manager

    @staticmethod
    def _parse_quantity(value: Any, field_name: str) -> Decimal:
        """Validate and parse a decimal quantity value."""
        try:
            dec = Decimal(str(value).strip())
            return dec
        except (InvalidOperation, TypeError):
            raise ValidationError(f"Invalid numeric quantity for {field_name}: '{value}'.")

    def get_inventory_items(
        self,
        search_term: str = "",
        category_id: int | None = None,
        status_filter: str = "all",
        active_only: bool = True,
    ) -> list[InventoryItem]:
        """Fetch inventory items filtered by search keyword, category, and stock health."""
        with self.db_manager.read_only() as conn:
            cursor = conn.cursor()
            query = """
                SELECT 
                    p.product_id, p.name, p.category_id, c.name AS category_name,
                    p.barcode, p.stock_quantity, p.min_stock, p.unit,
                    p.purchase_price, p.selling_price, p.is_active, p.expiry_date
                FROM products p
                JOIN categories c ON p.category_id = c.category_id
                WHERE 1=1
            """
            params: list[Any] = []

            if active_only:
                query += " AND p.is_active = 1"

            if category_id is not None:
                query += " AND p.category_id = ?"
                params.append(category_id)

            clean_search = search_term.strip()
            if clean_search:
                query += " AND (p.name LIKE ? OR p.barcode LIKE ?)"
                wildcard = f"%{clean_search}%"
                params.extend([wildcard, wildcard])

            if status_filter == "low_stock":
                query += " AND p.stock_quantity <= p.min_stock AND p.stock_quantity > 0.0"
            elif status_filter == "out_of_stock":
                query += " AND p.stock_quantity <= 0.0"
            elif status_filter == "healthy":
                query += " AND p.stock_quantity > p.min_stock"

            query += " ORDER BY p.stock_quantity ASC, p.name ASC;"
            cursor.execute(query, params)

            items = []
            for row in cursor.fetchall():
                items.append(
                    InventoryItem(
                        product_id=row["product_id"],
                        name=row["name"],
                        category_id=row["category_id"],
                        category_name=row["category_name"],
                        barcode=row["barcode"],
                        stock_quantity=Decimal(str(row["stock_quantity"])),
                        min_stock=Decimal(str(row["min_stock"])),
                        unit=row["unit"],
                        purchase_price=Decimal(row["purchase_price"]),
                        selling_price=Decimal(row["selling_price"]),
                        is_active=bool(row["is_active"]),
                        expiry_date=row["expiry_date"],
                    )
                )
            return items

    def get_inventory_summary(self) -> dict[str, Any]:
        """Compute aggregate stock metrics and asset valuation."""
        with self.db_manager.read_only() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT 
                    COUNT(*) as total_items,
                    SUM(CASE WHEN stock_quantity <= min_stock AND stock_quantity > 0 THEN 1 ELSE 0 END) as low_stock_count,
                    SUM(CASE WHEN stock_quantity <= 0 THEN 1 ELSE 0 END) as out_of_stock_count,
                    stock_quantity,
                    purchase_price,
                    selling_price
                FROM products
                WHERE is_active = 1;
                """
            )
            # Retrieve all rows to compute precise Decimal totals
            cursor.execute(
                """
                SELECT stock_quantity, min_stock, purchase_price, selling_price
                FROM products
                WHERE is_active = 1;
                """
            )
            rows = cursor.fetchall()

            total_items = len(rows)
            low_stock_count = 0
            out_of_stock_count = 0
            total_cost_val = Decimal("0.00")
            total_retail_val = Decimal("0.00")

            for row in rows:
                qty = Decimal(str(row["stock_quantity"]))
                min_stk = Decimal(str(row["min_stock"]))
                buy_prc = Decimal(row["purchase_price"])
                sell_prc = Decimal(row["selling_price"])

                if qty <= Decimal("0.00"):
                    out_of_stock_count += 1
                elif qty <= min_stk:
                    low_stock_count += 1

                total_cost_val += qty * buy_prc
                total_retail_val += qty * sell_prc

            return {
                "total_items": total_items,
                "low_stock_count": low_stock_count,
                "out_of_stock_count": out_of_stock_count,
                "healthy_count": total_items - (low_stock_count + out_of_stock_count),
                "total_cost_valuation": total_cost_val.quantize(Decimal("0.01")),
                "total_retail_valuation": total_retail_val.quantize(Decimal("0.01")),
                "potential_profit": (total_retail_val - total_cost_val).quantize(Decimal("0.01")),
            }

    def receive_stock(
        self,
        product_id: int,
        quantity: Any,
        reference_id: str = "",
        reason: str = "Supplier Stock In",
        user_id: int | None = None,
    ) -> InventoryItem:
        """Receive incoming stock units, adding to existing inventory in an atomic transaction."""
        qty_add = self._parse_quantity(quantity, "Received quantity")
        if qty_add <= Decimal("0.00"):
            raise ValidationError("Received quantity must be greater than zero.")

        clean_ref = reference_id.strip() or "PO-IN"
        clean_reason = reason.strip() or "Supplier Delivery"

        with self.db_manager.transaction() as conn:
            cursor = conn.cursor()

            # Lock and fetch current product state
            cursor.execute(
                """
                SELECT product_id, name, category_id, barcode, stock_quantity, min_stock,
                       unit, purchase_price, selling_price, is_active, expiry_date
                FROM products
                WHERE product_id = ?;
                """,
                (product_id,),
            )
            row = cursor.fetchone()
            if not row:
                raise ValidationError(f"Product with ID #{product_id} not found.")

            prev_stock = Decimal(str(row["stock_quantity"]))
            new_stock = prev_stock + qty_add

            # Update product stock
            cursor.execute(
                """
                UPDATE products
                SET stock_quantity = ?, updated_at = datetime('now', 'localtime')
                WHERE product_id = ?;
                """,
                (float(new_stock), product_id),
            )

            # Record immutable audit journal entry
            cursor.execute(
                """
                INSERT INTO stock_movements (
                    product_id, movement_type, quantity_delta, previous_stock,
                    new_stock, reason, reference_id, user_id
                )
                VALUES (?, 'purchase', ?, ?, ?, ?, ?, ?);
                """,
                (
                    product_id,
                    float(qty_add),
                    float(prev_stock),
                    float(new_stock),
                    clean_reason,
                    clean_ref,
                    user_id,
                ),
            )

            # Fetch category name
            cursor.execute("SELECT name FROM categories WHERE category_id = ?;", (row["category_id"],))
            cat_name = cursor.fetchone()[0]

            return InventoryItem(
                product_id=row["product_id"],
                name=row["name"],
                category_id=row["category_id"],
                category_name=cat_name,
                barcode=row["barcode"],
                stock_quantity=new_stock,
                min_stock=Decimal(str(row["min_stock"])),
                unit=row["unit"],
                purchase_price=Decimal(row["purchase_price"]),
                selling_price=Decimal(row["selling_price"]),
                is_active=bool(row["is_active"]),
                expiry_date=row["expiry_date"],
            )

    def adjust_stock(
        self,
        product_id: int,
        new_quantity: Any,
        reason: str,
        reference_id: str = "",
        user_id: int | None = None,
    ) -> InventoryItem:
        """Manually adjust stock to a verified physical count with auditable delta."""
        target_qty = self._parse_quantity(new_quantity, "New stock quantity")
        if target_qty < Decimal("0.00"):
            raise ValidationError("Stock quantity cannot be adjusted to a negative value.")

        clean_reason = reason.strip()
        if not clean_reason:
            raise ValidationError("A reason must be provided for manual stock adjustments.")

        clean_ref = reference_id.strip() or "MANUAL-ADJ"

        with self.db_manager.transaction() as conn:
            cursor = conn.cursor()

            # Lock and fetch current product state
            cursor.execute(
                """
                SELECT product_id, name, category_id, barcode, stock_quantity, min_stock,
                       unit, purchase_price, selling_price, is_active, expiry_date
                FROM products
                WHERE product_id = ?;
                """,
                (product_id,),
            )
            row = cursor.fetchone()
            if not row:
                raise ValidationError(f"Product with ID #{product_id} not found.")

            prev_stock = Decimal(str(row["stock_quantity"]))
            delta = target_qty - prev_stock

            if delta == Decimal("0.00"):
                raise ValidationError("New stock count is identical to existing stock count. No adjustment needed.")

            # Update product stock
            cursor.execute(
                """
                UPDATE products
                SET stock_quantity = ?, updated_at = datetime('now', 'localtime')
                WHERE product_id = ?;
                """,
                (float(target_qty), product_id),
            )

            # Record audit journal entry
            cursor.execute(
                """
                INSERT INTO stock_movements (
                    product_id, movement_type, quantity_delta, previous_stock,
                    new_stock, reason, reference_id, user_id
                )
                VALUES (?, 'adjustment', ?, ?, ?, ?, ?, ?);
                """,
                (
                    product_id,
                    float(delta),
                    float(prev_stock),
                    float(target_qty),
                    clean_reason,
                    clean_ref,
                    user_id,
                ),
            )

            cursor.execute("SELECT name FROM categories WHERE category_id = ?;", (row["category_id"],))
            cat_name = cursor.fetchone()[0]

            return InventoryItem(
                product_id=row["product_id"],
                name=row["name"],
                category_id=row["category_id"],
                category_name=cat_name,
                barcode=row["barcode"],
                stock_quantity=target_qty,
                min_stock=Decimal(str(row["min_stock"])),
                unit=row["unit"],
                purchase_price=Decimal(row["purchase_price"]),
                selling_price=Decimal(row["selling_price"]),
                is_active=bool(row["is_active"]),
                expiry_date=row["expiry_date"],
            )

    def get_stock_movements(
        self,
        product_id: int | None = None,
        movement_type: str | None = None,
        limit: int = 200,
    ) -> list[StockMovement]:
        """Query chronological stock movements for auditing."""
        with self.db_manager.read_only() as conn:
            cursor = conn.cursor()
            query = """
                SELECT 
                    m.movement_id, m.product_id, p.name AS product_name, c.name AS category_name,
                    m.movement_type, m.quantity_delta, m.previous_stock, m.new_stock,
                    m.reason, m.reference_id, m.user_id, m.created_at
                FROM stock_movements m
                JOIN products p ON m.product_id = p.product_id
                JOIN categories c ON p.category_id = c.category_id
                WHERE 1=1
            """
            params: list[Any] = []

            if product_id is not None:
                query += " AND m.product_id = ?"
                params.append(product_id)

            if movement_type and movement_type != "all":
                query += " AND m.movement_type = ?"
                params.append(movement_type)

            query += " ORDER BY m.created_at DESC, m.movement_id DESC LIMIT ?;"
            params.append(limit)

            cursor.execute(query, params)

            movements = []
            for row in cursor.fetchall():
                movements.append(
                    StockMovement(
                        movement_id=row["movement_id"],
                        product_id=row["product_id"],
                        product_name=row["product_name"],
                        category_name=row["category_name"],
                        movement_type=row["movement_type"],
                        quantity_delta=Decimal(str(row["quantity_delta"])),
                        previous_stock=Decimal(str(row["previous_stock"])),
                        new_stock=Decimal(str(row["new_stock"])),
                        reason=row["reason"] or "",
                        reference_id=row["reference_id"] or "",
                        user_id=row["user_id"],
                        created_at=row["created_at"],
                    )
                )
            return movements
