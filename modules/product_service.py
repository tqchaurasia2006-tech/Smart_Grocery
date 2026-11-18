"""Product and category business logic and service layer for Smart Grocery.

Enforces business rules including barcode uniqueness, exact Decimal price
arithmetic, non-negative stock invariants, and soft deactivation to preserve
historical transaction references.
"""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import sqlite3
from typing import Any

from database.connection import DatabaseManager


class ValidationError(Exception):
    """Raised when user input fails business rule validation."""


@dataclass
class Category:
    category_id: int
    name: str
    description: str = ""
    is_active: bool = True
    created_at: str = ""


@dataclass
class Product:
    product_id: int
    name: str
    category_id: int
    category_name: str
    barcode: str | None
    purchase_price: Decimal
    selling_price: Decimal
    unit: str
    stock_quantity: Decimal
    min_stock: Decimal
    is_active: bool
    created_at: str = ""
    updated_at: str = ""
    expiry_date: str | None = None

    @property
    def is_low_stock(self) -> bool:
        """Return True if current stock is at or below the minimum threshold."""
        return self.is_active and self.stock_quantity <= self.min_stock

    @property
    def margin_amount(self) -> Decimal:
        """Return absolute gross profit margin per unit."""
        return self.selling_price - self.purchase_price

    @property
    def margin_percentage(self) -> Decimal:
        """Return percentage markup margin over selling price."""
        if self.selling_price <= Decimal("0.00"):
            return Decimal("0.00")
        return ((self.margin_amount / self.selling_price) * Decimal("100")).quantize(Decimal("0.01"))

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


class ProductService:
    """Manages business operations for product catalog and categories."""

    def __init__(self, db_manager: DatabaseManager) -> None:
        self.db_manager = db_manager

    # -------------------------------------------------------------------------
    # Category Management
    # -------------------------------------------------------------------------

    def get_categories(self, active_only: bool = True) -> list[Category]:
        """Retrieve categories sorted alphabetically."""
        with self.db_manager.read_only() as conn:
            cursor = conn.cursor()
            query = "SELECT category_id, name, description, is_active, created_at FROM categories"
            if active_only:
                query += " WHERE is_active = 1"
            query += " ORDER BY name ASC;"
            cursor.execute(query)
            return [
                Category(
                    category_id=row["category_id"],
                    name=row["name"],
                    description=row["description"] or "",
                    is_active=bool(row["is_active"]),
                    created_at=row["created_at"],
                )
                for row in cursor.fetchall()
            ]

    def create_category(self, name: str, description: str = "") -> Category:
        """Create a new product category."""
        clean_name = name.strip()
        if not clean_name:
            raise ValidationError("Category name cannot be empty.")

        with self.db_manager.transaction() as conn:
            cursor = conn.cursor()
            try:
                cursor.execute(
                    """
                    INSERT INTO categories (name, description, is_active)
                    VALUES (?, ?, 1);
                    """,
                    (clean_name, description.strip()),
                )
                cat_id = cursor.lastrowid
                cursor.execute("SELECT created_at FROM categories WHERE category_id = ?;", (cat_id,))
                created_at = cursor.fetchone()[0]
                return Category(
                    category_id=cat_id,
                    name=clean_name,
                    description=description.strip(),
                    is_active=True,
                    created_at=created_at,
                )
            except sqlite3.IntegrityError:
                raise ValidationError(f"A category named '{clean_name}' already exists.")

    def update_category(
        self,
        category_id: int,
        name: str,
        description: str = "",
        is_active: bool = True,
    ) -> Category:
        """Update an existing category's details."""
        clean_name = name.strip()
        if not clean_name:
            raise ValidationError("Category name cannot be empty.")

        with self.db_manager.transaction() as conn:
            cursor = conn.cursor()
            try:
                cursor.execute(
                    """
                    UPDATE categories
                    SET name = ?, description = ?, is_active = ?
                    WHERE category_id = ?;
                    """,
                    (clean_name, description.strip(), 1 if is_active else 0, category_id),
                )
                if cursor.rowcount == 0:
                    raise ValidationError("Category not found.")

                cursor.execute("SELECT created_at FROM categories WHERE category_id = ?;", (category_id,))
                created_at = cursor.fetchone()[0]
                return Category(
                    category_id=category_id,
                    name=clean_name,
                    description=description.strip(),
                    is_active=is_active,
                    created_at=created_at,
                )
            except sqlite3.IntegrityError:
                raise ValidationError(f"A category named '{clean_name}' already exists.")

    # -------------------------------------------------------------------------
    # Product Management
    # -------------------------------------------------------------------------

    @staticmethod
    def _parse_decimal(value: Any, field_name: str) -> Decimal:
        """Parse and sanitize a monetary decimal value."""
        try:
            dec = Decimal(str(value).strip())
            if dec < Decimal("0.00"):
                raise ValidationError(f"{field_name} cannot be negative.")
            return dec.quantize(Decimal("0.01"))
        except (InvalidOperation, TypeError):
            raise ValidationError(f"Invalid decimal value for {field_name}: '{value}'.")

    @staticmethod
    def _parse_quantity(value: Any, field_name: str) -> Decimal:
        """Parse and sanitize a stock quantity decimal."""
        try:
            dec = Decimal(str(value).strip())
            if dec < Decimal("0.00"):
                raise ValidationError(f"{field_name} cannot be negative.")
            return dec
        except (InvalidOperation, TypeError):
            raise ValidationError(f"Invalid numeric value for {field_name}: '{value}'.")

    def get_products(
        self,
        search_term: str = "",
        category_id: int | None = None,
        active_only: bool = True,
    ) -> list[Product]:
        """Search and filter products across names, barcodes, and categories."""
        with self.db_manager.read_only() as conn:
            cursor = conn.cursor()
            query = """
                SELECT 
                    p.product_id, p.name, p.category_id, c.name AS category_name,
                    p.barcode, p.purchase_price, p.selling_price, p.unit,
                    p.stock_quantity, p.min_stock, p.is_active, p.created_at, p.updated_at,
                    p.expiry_date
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

            query += " ORDER BY p.name ASC;"
            cursor.execute(query, params)

            products = []
            for row in cursor.fetchall():
                products.append(
                    Product(
                        product_id=row["product_id"],
                        name=row["name"],
                        category_id=row["category_id"],
                        category_name=row["category_name"],
                        barcode=row["barcode"],
                        purchase_price=Decimal(row["purchase_price"]),
                        selling_price=Decimal(row["selling_price"]),
                        unit=row["unit"],
                        stock_quantity=Decimal(str(row["stock_quantity"])),
                        min_stock=Decimal(str(row["min_stock"])),
                        is_active=bool(row["is_active"]),
                        created_at=row["created_at"],
                        updated_at=row["updated_at"],
                        expiry_date=row["expiry_date"],
                    )
                )
            return products

    def search_pos_products(self, query_term: str, limit: int = 20) -> list[Product]:
        """Search products for POS terminal strictly and exclusively by product name or barcode.

        Prioritizes exact barcode matches, then prefix matches, then substring matches.
        Excludes inactive products, descriptions, categories, and IDs.
        """
        clean_q = query_term.strip()
        if not clean_q:
            return []

        with self.db_manager.read_only() as conn:
            cursor = conn.cursor()
            wildcard = f"%{clean_q}%"
            prefix = f"{clean_q}%"
            cursor.execute(
                """
                SELECT 
                    p.product_id, p.name, p.category_id, c.name AS category_name,
                    p.barcode, p.purchase_price, p.selling_price, p.unit,
                    p.stock_quantity, p.min_stock, p.is_active, p.created_at, p.updated_at,
                    p.expiry_date
                FROM products p
                JOIN categories c ON p.category_id = c.category_id
                WHERE p.is_active = 1
                  AND (p.name LIKE ? OR p.barcode LIKE ?)
                ORDER BY
                    CASE
                        WHEN p.barcode = ? THEN 1
                        WHEN p.barcode LIKE ? THEN 2
                        WHEN p.name LIKE ? THEN 3
                        ELSE 4
                    END,
                    p.name ASC
                LIMIT ?;
                """,
                (wildcard, wildcard, clean_q, prefix, prefix, limit),
            )
            return [
                Product(
                    product_id=row["product_id"],
                    name=row["name"],
                    category_id=row["category_id"],
                    category_name=row["category_name"],
                    barcode=row["barcode"],
                    purchase_price=Decimal(row["purchase_price"]),
                    selling_price=Decimal(row["selling_price"]),
                    unit=row["unit"],
                    stock_quantity=Decimal(str(row["stock_quantity"])),
                    min_stock=Decimal(str(row["min_stock"])),
                    is_active=bool(row["is_active"]),
                    created_at=row["created_at"],
                    updated_at=row["updated_at"],
                    expiry_date=row["expiry_date"],
                )
                for row in cursor.fetchall()
            ]

    def get_product_by_id(self, product_id: int) -> Product | None:
        """Fetch a single product by its primary key ID."""
        with self.db_manager.read_only() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT 
                    p.product_id, p.name, p.category_id, c.name AS category_name,
                    p.barcode, p.purchase_price, p.selling_price, p.unit,
                    p.stock_quantity, p.min_stock, p.is_active, p.created_at, p.updated_at,
                    p.expiry_date
                FROM products p
                JOIN categories c ON p.category_id = c.category_id
                WHERE p.product_id = ?;
                """,
                (product_id,),
            )
            row = cursor.fetchone()
            if not row:
                return None

            return Product(
                product_id=row["product_id"],
                name=row["name"],
                category_id=row["category_id"],
                category_name=row["category_name"],
                barcode=row["barcode"],
                purchase_price=Decimal(row["purchase_price"]),
                selling_price=Decimal(row["selling_price"]),
                unit=row["unit"],
                stock_quantity=Decimal(str(row["stock_quantity"])),
                min_stock=Decimal(str(row["min_stock"])),
                is_active=bool(row["is_active"]),
                created_at=row["created_at"],
                updated_at=row["updated_at"],
                expiry_date=row["expiry_date"],
            )

    def get_product_by_barcode(self, barcode: str) -> Product | None:
        """Lookup an active product by exact barcode match (used in scanner workflows)."""
        clean_barcode = barcode.strip()
        if not clean_barcode:
            return None

        with self.db_manager.read_only() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT 
                    p.product_id, p.name, p.category_id, c.name AS category_name,
                    p.barcode, p.purchase_price, p.selling_price, p.unit,
                    p.stock_quantity, p.min_stock, p.is_active, p.created_at, p.updated_at,
                    p.expiry_date
                FROM products p
                JOIN categories c ON p.category_id = c.category_id
                WHERE p.barcode = ? AND p.is_active = 1;
                """,
                (clean_barcode,),
            )
            row = cursor.fetchone()
            if not row:
                return None

            return Product(
                product_id=row["product_id"],
                name=row["name"],
                category_id=row["category_id"],
                category_name=row["category_name"],
                barcode=row["barcode"],
                purchase_price=Decimal(row["purchase_price"]),
                selling_price=Decimal(row["selling_price"]),
                unit=row["unit"],
                stock_quantity=Decimal(str(row["stock_quantity"])),
                min_stock=Decimal(str(row["min_stock"])),
                is_active=bool(row["is_active"]),
                created_at=row["created_at"],
                updated_at=row["updated_at"],
                expiry_date=row["expiry_date"],
            )

    def create_product(
        self,
        name: str,
        category_id: int,
        purchase_price: Any,
        selling_price: Any,
        barcode: str | None = None,
        unit: str = "pcs",
        initial_stock: Any = 0.0,
        min_stock: Any = 5.0,
        user_id: int | None = None,
        expiry_date: str | None = None,
    ) -> Product:
        """Create a new product catalog entry and record its initial stock movement."""
        clean_name = name.strip()
        if not clean_name:
            raise ValidationError("Product name cannot be empty.")

        clean_barcode = barcode.strip() if barcode and barcode.strip() else None
        dec_purchase = self._parse_decimal(purchase_price, "Purchase price")
        dec_selling = self._parse_decimal(selling_price, "Selling price")
        dec_stock = self._parse_quantity(initial_stock, "Initial stock")
        dec_min_stock = self._parse_quantity(min_stock, "Minimum stock")
        clean_unit = unit.strip() or "pcs"

        clean_expiry: str | None = None
        if expiry_date is not None and str(expiry_date).strip():
            raw_exp = str(expiry_date).strip()[:10]
            try:
                date.fromisoformat(raw_exp)
                clean_expiry = raw_exp
            except (ValueError, TypeError):
                raise ValidationError(f"Invalid expiry date format: '{expiry_date}'. Use YYYY-MM-DD.")

        with self.db_manager.transaction() as conn:
            cursor = conn.cursor()

            # Verify category exists
            cursor.execute("SELECT category_id, name FROM categories WHERE category_id = ?;", (category_id,))
            cat_row = cursor.fetchone()
            if not cat_row:
                raise ValidationError("Selected category does not exist.")
            cat_name = cat_row["name"]

            # Enforce barcode uniqueness if barcode provided
            if clean_barcode:
                cursor.execute(
                    "SELECT product_id, name FROM products WHERE barcode = ?;",
                    (clean_barcode,),
                )
                existing = cursor.fetchone()
                if existing:
                    raise ValidationError(
                        f"Barcode '{clean_barcode}' is already assigned to product '{existing['name']}'."
                    )

            try:
                cursor.execute(
                    """
                    INSERT INTO products (
                        name, category_id, barcode, purchase_price, selling_price,
                        unit, stock_quantity, min_stock, is_active, expiry_date
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?);
                    """,
                    (
                        clean_name,
                        category_id,
                        clean_barcode,
                        str(dec_purchase),
                        str(dec_selling),
                        clean_unit,
                        float(dec_stock),
                        float(dec_min_stock),
                        clean_expiry,
                    ),
                )
                prod_id = cursor.lastrowid

                # Record auditable initial stock movement if initial stock > 0
                if dec_stock > Decimal("0.00"):
                    cursor.execute(
                        """
                        INSERT INTO stock_movements (
                            product_id, movement_type, quantity_delta, previous_stock,
                            new_stock, reason, reference_id, user_id
                        )
                        VALUES (?, 'initial', ?, 0.0, ?, 'Initial inventory stock on creation', 'CATALOG_INIT', ?);
                        """,
                        (prod_id, float(dec_stock), float(dec_stock), user_id),
                    )

                cursor.execute("SELECT created_at, updated_at FROM products WHERE product_id = ?;", (prod_id,))
                time_row = cursor.fetchone()

                return Product(
                    product_id=prod_id,
                    name=clean_name,
                    category_id=category_id,
                    category_name=cat_name,
                    barcode=clean_barcode,
                    purchase_price=dec_purchase,
                    selling_price=dec_selling,
                    unit=clean_unit,
                    stock_quantity=dec_stock,
                    min_stock=dec_min_stock,
                    is_active=True,
                    created_at=time_row["created_at"],
                    updated_at=time_row["updated_at"],
                    expiry_date=clean_expiry,
                )
            except sqlite3.IntegrityError as e:
                raise ValidationError(f"Database constraint violation: {e}")

    def update_product(
        self,
        product_id: int,
        name: str,
        category_id: int,
        purchase_price: Any,
        selling_price: Any,
        barcode: str | None = None,
        unit: str = "pcs",
        min_stock: Any = 5.0,
        expiry_date: str | None = None,
    ) -> Product:
        """Update existing product details (preserves current stock quantity and history)."""
        clean_name = name.strip()
        if not clean_name:
            raise ValidationError("Product name cannot be empty.")

        clean_barcode = barcode.strip() if barcode and barcode.strip() else None
        dec_purchase = self._parse_decimal(purchase_price, "Purchase price")
        dec_selling = self._parse_decimal(selling_price, "Selling price")
        dec_min_stock = self._parse_quantity(min_stock, "Minimum stock")
        clean_unit = unit.strip() or "pcs"

        clean_expiry: str | None = None
        if expiry_date is not None and str(expiry_date).strip():
            raw_exp = str(expiry_date).strip()[:10]
            try:
                date.fromisoformat(raw_exp)
                clean_expiry = raw_exp
            except (ValueError, TypeError):
                raise ValidationError(f"Invalid expiry date format: '{expiry_date}'. Use YYYY-MM-DD.")

        with self.db_manager.transaction() as conn:
            cursor = conn.cursor()

            # Verify product exists
            cursor.execute("SELECT stock_quantity, is_active FROM products WHERE product_id = ?;", (product_id,))
            prod_row = cursor.fetchone()
            if not prod_row:
                raise ValidationError("Product not found.")
            current_stock = Decimal(str(prod_row["stock_quantity"]))
            is_active = bool(prod_row["is_active"])

            # Verify category exists
            cursor.execute("SELECT name FROM categories WHERE category_id = ?;", (category_id,))
            cat_row = cursor.fetchone()
            if not cat_row:
                raise ValidationError("Selected category does not exist.")
            cat_name = cat_row["name"]

            # Enforce barcode uniqueness against other products
            if clean_barcode:
                cursor.execute(
                    "SELECT product_id, name FROM products WHERE barcode = ? AND product_id != ?;",
                    (clean_barcode, product_id),
                )
                existing = cursor.fetchone()
                if existing:
                    raise ValidationError(
                        f"Barcode '{clean_barcode}' is already assigned to product '{existing['name']}'."
                    )

            try:
                cursor.execute(
                    """
                    UPDATE products
                    SET name = ?, category_id = ?, barcode = ?, purchase_price = ?,
                        selling_price = ?, unit = ?, min_stock = ?, expiry_date = ?,
                        updated_at = datetime('now', 'localtime')
                    WHERE product_id = ?;
                    """,
                    (
                        clean_name,
                        category_id,
                        clean_barcode,
                        str(dec_purchase),
                        str(dec_selling),
                        clean_unit,
                        float(dec_min_stock),
                        clean_expiry,
                        product_id,
                    ),
                )

                cursor.execute("SELECT created_at, updated_at FROM products WHERE product_id = ?;", (product_id,))
                time_row = cursor.fetchone()

                return Product(
                    product_id=product_id,
                    name=clean_name,
                    category_id=category_id,
                    category_name=cat_name,
                    barcode=clean_barcode,
                    purchase_price=dec_purchase,
                    selling_price=dec_selling,
                    unit=clean_unit,
                    stock_quantity=current_stock,
                    min_stock=dec_min_stock,
                    is_active=is_active,
                    created_at=time_row["created_at"],
                    updated_at=time_row["updated_at"],
                    expiry_date=clean_expiry,
                )
            except sqlite3.IntegrityError as e:
                raise ValidationError(f"Database constraint violation: {e}")

    def deactivate_product(self, product_id: int) -> bool:
        """Soft-deactivate a product. Never hard-deletes to protect historical billing records."""
        with self.db_manager.transaction() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE products
                SET is_active = 0, updated_at = datetime('now', 'localtime')
                WHERE product_id = ?;
                """,
                (product_id,),
            )
            return cursor.rowcount > 0

    def reactivate_product(self, product_id: int) -> bool:
        """Reactivate a previously deactivated product."""
        with self.db_manager.transaction() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE products
                SET is_active = 1, updated_at = datetime('now', 'localtime')
                WHERE product_id = ?;
                """,
                (product_id,),
            )
            return cursor.rowcount > 0
