"""Point of Sale (POS) billing and transaction service layer for Smart Grocery.

Enforces exact Decimal arithmetic, cart line calculations, stock availability
verification, atomic checkout execution, frozen historical price snapshots,
and auditable stock deductions.
"""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
import sqlite3
from typing import Any

from database.connection import DatabaseManager
from modules.product_service import Product, ValidationError


@dataclass
class CartItem:
    product_id: int
    name: str
    barcode: str | None
    unit: str
    unit_price: Decimal
    quantity: Decimal
    available_stock: Decimal

    @property
    def line_total(self) -> Decimal:
        """Calculate line item total amount rounded to 2 decimal places."""
        return (self.quantity * self.unit_price).quantize(Decimal("0.01"))


@dataclass
class Cart:
    items: list[CartItem] = field(default_factory=list)
    discount_type: str = "fixed"  # 'fixed' (₹) or 'percent' (%)
    discount_value: Decimal = Decimal("0.00")
    tax_rate_percent: Decimal = Decimal("0.00")

    def find_item(self, product_id: int) -> CartItem | None:
        """Find an existing item in the cart by product ID."""
        for item in self.items:
            if item.product_id == product_id:
                return item
        return None

    def add_product(self, product: Product, quantity: Decimal = Decimal("1.0")) -> CartItem:
        """Add product to cart or increment quantity if already present."""
        if quantity <= Decimal("0.00"):
            raise ValidationError("Quantity to add must be greater than zero.")

        if product.stock_quantity <= Decimal("0.00"):
            raise ValidationError(f"'{product.name}' is currently out of stock.")

        existing = self.find_item(product.product_id)
        if existing:
            new_qty = existing.quantity + quantity
            if new_qty > product.stock_quantity:
                raise ValidationError(
                    f"Cannot add {quantity:g} more. Available stock for '{product.name}' is {product.stock_quantity:g} {product.unit} (already in cart: {existing.quantity:g})."
                )
            existing.quantity = new_qty
            existing.available_stock = product.stock_quantity
            return existing

        if quantity > product.stock_quantity:
            raise ValidationError(
                f"Requested quantity ({quantity:g}) exceeds available stock ({product.stock_quantity:g} {product.unit}) for '{product.name}'."
            )

        new_item = CartItem(
            product_id=product.product_id,
            name=product.name,
            barcode=product.barcode,
            unit=product.unit,
            unit_price=product.selling_price,
            quantity=quantity,
            available_stock=product.stock_quantity,
        )
        self.items.append(new_item)
        return new_item

    def update_quantity(self, product_id: int, new_quantity: Decimal) -> None:
        """Update quantity of an existing item in cart."""
        item = self.find_item(product_id)
        if not item:
            raise ValidationError("Item not found in cart.")

        if new_quantity <= Decimal("0.00"):
            self.remove_item(product_id)
            return

        if new_quantity > item.available_stock:
            raise ValidationError(
                f"Quantity ({new_quantity:g}) exceeds available stock ({item.available_stock:g} {item.unit}) for '{item.name}'."
            )

        item.quantity = new_quantity

    def remove_item(self, product_id: int) -> None:
        """Remove an item from cart."""
        self.items = [item for item in self.items if item.product_id != product_id]

    def clear(self) -> None:
        """Clear all items and reset discounts."""
        self.items.clear()
        self.discount_value = Decimal("0.00")

    @property
    def is_empty(self) -> bool:
        return len(self.items) == 0

    @property
    def total_units(self) -> Decimal:
        """Sum of all item quantities in the cart."""
        return sum((item.quantity for item in self.items), Decimal("0.0"))

    @property
    def subtotal(self) -> Decimal:
        """Sum of all line totals."""
        return sum((item.line_total for item in self.items), Decimal("0.00")).quantize(Decimal("0.01"))

    @property
    def discount_amount(self) -> Decimal:
        """Calculated discount in currency minor units."""
        sub = self.subtotal
        if sub <= Decimal("0.00") or self.discount_value <= Decimal("0.00"):
            return Decimal("0.00")

        if self.discount_type == "percent":
            amt = (sub * (self.discount_value / Decimal("100"))).quantize(Decimal("0.01"))
            return min(amt, sub)
        return min(self.discount_value.quantize(Decimal("0.01")), sub)

    @property
    def taxable_subtotal(self) -> Decimal:
        """Amount subject to tax after deducting discounts."""
        return max(Decimal("0.00"), self.subtotal - self.discount_amount)

    @property
    def tax_amount(self) -> Decimal:
        """Calculated tax amount based on taxable subtotal."""
        if self.tax_rate_percent <= Decimal("0.00"):
            return Decimal("0.00")
        return (self.taxable_subtotal * (self.tax_rate_percent / Decimal("100"))).quantize(Decimal("0.01"))

    @property
    def total_amount(self) -> Decimal:
        """Final payable amount: (Subtotal - Discount) + Tax."""
        return (self.taxable_subtotal + self.tax_amount).quantize(Decimal("0.01"))


@dataclass
class CompletedSale:
    sale_id: int
    invoice_number: str
    customer_name: str
    customer_phone: str
    subtotal: Decimal
    discount: Decimal
    tax: Decimal
    total_amount: Decimal
    payment_method: str
    items: list[CartItem]
    created_at: str


class BillingService:
    """Manages point of sale cart checkout, atomic commits, and invoice numbering."""

    def __init__(self, db_manager: DatabaseManager) -> None:
        self.db_manager = db_manager

    def generate_invoice_number(self, conn: sqlite3.Connection) -> str:
        """Generate a sequential, daily unique invoice number: INV-YYYYMMDD-XXXX."""
        today_str = datetime.now().strftime("%Y%m%d")
        prefix = f"INV-{today_str}-"

        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT invoice_number FROM sales
            WHERE invoice_number LIKE ?
            ORDER BY sale_id DESC LIMIT 1;
            """,
            (f"{prefix}%",),
        )
        row = cursor.fetchone()

        if row:
            last_code = row["invoice_number"]
            try:
                seq = int(last_code.split("-")[-1]) + 1
            except (ValueError, IndexError):
                seq = 1
        else:
            seq = 1

        return f"{prefix}{seq:04d}"

    def checkout(
        self,
        cart: Cart,
        payment_method: str = "cash",
        customer_name: str = "",
        customer_phone: str = "",
        notes: str = "",
        user_id: int | None = None,
    ) -> CompletedSale:
        """Execute an atomic POS checkout transaction.

        Commits the sale record, freezes item prices in sale_items,
        deducts product stock quantities, and appends auditable 'sale' stock movements.
        Rolls back completely if any stock level check or constraint fails.
        """
        if cart.is_empty:
            raise ValidationError("Cannot checkout an empty cart. Please add items first.")

        valid_methods = {"cash", "upi", "card", "split"}
        clean_method = payment_method.strip().lower()
        if clean_method not in valid_methods:
            raise ValidationError(f"Invalid payment method: '{payment_method}'. Allowed: {valid_methods}")

        with self.db_manager.transaction() as conn:
            cursor = conn.cursor()

            # 1. Fallback user_id if not provided: resolve default admin user
            if user_id is None:
                cursor.execute("SELECT user_id FROM users WHERE is_active = 1 LIMIT 1;")
                u_row = cursor.fetchone()
                user_id = u_row["user_id"] if u_row else 1

            # 2. Strict stock re-verification inside the transaction boundary
            for item in cart.items:
                cursor.execute(
                    """
                    SELECT product_id, name, stock_quantity, is_active
                    FROM products
                    WHERE product_id = ?;
                    """,
                    (item.product_id,),
                )
                prod_row = cursor.fetchone()
                if not prod_row:
                    raise ValidationError(f"Product '{item.name}' (ID #{item.product_id}) no longer exists.")

                if not prod_row["is_active"]:
                    raise ValidationError(f"Product '{item.name}' has been deactivated and cannot be sold.")

                current_stock = Decimal(str(prod_row["stock_quantity"]))
                if item.quantity > current_stock:
                    raise ValidationError(
                        f"Insufficient stock for '{item.name}'. Requested: {item.quantity:g} {item.unit}, Available: {current_stock:g} {item.unit}."
                    )

            # 3. Generate unique sequential invoice number
            invoice_num = self.generate_invoice_number(conn)

            # 4. Insert master sale record
            cursor.execute(
                """
                INSERT INTO sales (
                    invoice_number, user_id, customer_name, customer_phone,
                    subtotal, discount, tax, total_amount, payment_method, notes
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    invoice_num,
                    user_id,
                    customer_name.strip() or "Walk-in Customer",
                    customer_phone.strip(),
                    str(cart.subtotal),
                    str(cart.discount_amount),
                    str(cart.tax_amount),
                    str(cart.total_amount),
                    clean_method,
                    notes.strip(),
                ),
            )
            sale_id = cursor.lastrowid

            # 5. Insert sale items & deduct inventory in single transaction
            for item in cart.items:
                # 5a. Freeze line item with selling price at sale time
                cursor.execute(
                    """
                    INSERT INTO sale_items (
                        sale_id, product_id, product_name, quantity, unit_price, line_total
                    )
                    VALUES (?, ?, ?, ?, ?, ?);
                    """,
                    (
                        sale_id,
                        item.product_id,
                        item.name,
                        float(item.quantity),
                        str(item.unit_price),
                        str(item.line_total),
                    ),
                )

                # 5b. Fetch exact previous stock before deduction
                cursor.execute("SELECT stock_quantity FROM products WHERE product_id = ?;", (item.product_id,))
                prev_stock = Decimal(str(cursor.fetchone()[0]))
                new_stock = prev_stock - item.quantity

                # 5c. Deduct stock from products table
                cursor.execute(
                    """
                    UPDATE products
                    SET stock_quantity = ?, updated_at = datetime('now', 'localtime')
                    WHERE product_id = ?;
                    """,
                    (float(new_stock), item.product_id),
                )

                # 5d. Record auditable movement in stock_movements
                cursor.execute(
                    """
                    INSERT INTO stock_movements (
                        product_id, movement_type, quantity_delta, previous_stock,
                        new_stock, reason, reference_id, user_id
                    )
                    VALUES (?, 'sale', ?, ?, ?, 'POS Checkout Sale', ?, ?);
                    """,
                    (
                        item.product_id,
                        float(-item.quantity),
                        float(prev_stock),
                        float(new_stock),
                        invoice_num,
                        user_id,
                    ),
                )

            cursor.execute("SELECT created_at FROM sales WHERE sale_id = ?;", (sale_id,))
            created_at = cursor.fetchone()[0]

            return CompletedSale(
                sale_id=sale_id,
                invoice_number=invoice_num,
                customer_name=customer_name.strip() or "Walk-in Customer",
                customer_phone=customer_phone.strip(),
                subtotal=cart.subtotal,
                discount=cart.discount_amount,
                tax=cart.tax_amount,
                total_amount=cart.total_amount,
                payment_method=clean_method,
                items=list(cart.items),
                created_at=created_at,
            )
