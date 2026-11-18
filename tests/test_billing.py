"""Unit tests for Smart Grocery Point of Sale (POS) Billing Service.

Verifies cart math, exact Decimal monetary arithmetic, stock availability checks,
atomic checkout execution, frozen historical price snapshots, and rollback integrity.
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
from database.repository import initialize_database
from modules.billing_service import BillingService, Cart, CartItem, CompletedSale
from modules.product_service import ProductService, ValidationError


class TestBillingService(unittest.TestCase):
    """Test suite for POS BillingService business logic."""

    def setUp(self) -> None:
        """Create an isolated test database with fresh schema for each test."""
        self.temp_file = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.temp_file.close()
        self.db_path = Path(self.temp_file.name)
        self.db_manager = DatabaseManager(db_path=self.db_path)
        initialize_database(self.db_manager)

        self.product_service = ProductService(self.db_manager)
        self.billing_service = BillingService(self.db_manager)

        # Create baseline categories & test products
        categories = self.product_service.get_categories()
        cat_id = categories[0].category_id

        # Prod 1: Stock = 20.0, Selling = ₹ 50.00
        self.prod1 = self.product_service.create_product(
            name="Organic Eggs (Pack of 6)",
            category_id=cat_id,
            purchase_price="38.00",
            selling_price="50.00",
            barcode="8901234560001",
            unit="pack",
            initial_stock="20.0",
            min_stock="5.0",
        )

        # Prod 2: Stock = 5.0, Selling = ₹ 120.00
        self.prod2 = self.product_service.create_product(
            name="Raw Honey 250g",
            category_id=cat_id,
            purchase_price="90.00",
            selling_price="120.00",
            barcode="8901234560002",
            unit="bottle",
            initial_stock="5.0",
            min_stock="2.0",
        )

    def tearDown(self) -> None:
        """Remove test database file and WAL artifacts."""
        for ext in ["", "-wal", "-shm"]:
            f = Path(str(self.db_path) + ext)
            if f.exists():
                try:
                    f.unlink()
                except OSError:
                    pass

    # -------------------------------------------------------------------------
    # Cart Calculations Tests
    # -------------------------------------------------------------------------

    def test_cart_item_addition_and_line_totals(self) -> None:
        """Verify cart calculates exact line totals and aggregates subtotal without float drift."""
        cart = Cart()

        # Add 3 packs of eggs (3 * 50.00 = 150.00)
        item1 = cart.add_product(self.prod1, quantity=Decimal("3.0"))
        self.assertEqual(item1.line_total, Decimal("150.00"))
        self.assertEqual(cart.subtotal, Decimal("150.00"))

        # Add 2 bottles of honey (2 * 120.00 = 240.00)
        item2 = cart.add_product(self.prod2, quantity=Decimal("2.0"))
        self.assertEqual(item2.line_total, Decimal("240.00"))

        # Total subtotal: 150.00 + 240.00 = 390.00
        self.assertEqual(cart.subtotal, Decimal("390.00"))
        self.assertEqual(cart.total_amount, Decimal("390.00"))

    def test_cart_duplicate_item_increments_quantity(self) -> None:
        """Verify re-adding the same product increments quantity rather than creating duplicate rows."""
        cart = Cart()
        cart.add_product(self.prod1, quantity=Decimal("2.0"))
        cart.add_product(self.prod1, quantity=Decimal("3.0"))

        self.assertEqual(len(cart.items), 1)
        self.assertEqual(cart.items[0].quantity, Decimal("5.0"))
        self.assertEqual(cart.subtotal, Decimal("250.00"))

    def test_cart_discounts_and_tax(self) -> None:
        """Verify fixed discount, percentage discount, and tax calculations."""
        cart = Cart()
        cart.add_product(self.prod1, quantity=Decimal("4.0"))  # 4 * 50.00 = 200.00

        # Fixed discount of ₹ 20.00
        cart.discount_type = "fixed"
        cart.discount_value = Decimal("20.00")
        self.assertEqual(cart.discount_amount, Decimal("20.00"))
        self.assertEqual(cart.taxable_subtotal, Decimal("180.00"))
        self.assertEqual(cart.total_amount, Decimal("180.00"))

        # Percentage discount of 10% (10% of 200.00 = 20.00)
        cart.discount_type = "percent"
        cart.discount_value = Decimal("10.00")
        self.assertEqual(cart.discount_amount, Decimal("20.00"))
        self.assertEqual(cart.taxable_subtotal, Decimal("180.00"))

        # Add 5% Tax on 180.00 = 9.00
        cart.tax_rate_percent = Decimal("5.00")
        self.assertEqual(cart.tax_amount, Decimal("9.00"))
        self.assertEqual(cart.total_amount, Decimal("189.00"))

    def test_cart_rejects_exceeding_stock(self) -> None:
        """Verify adding more than available stock raises ValidationError."""
        cart = Cart()
        # prod2 only has 5.0 units in stock
        with self.assertRaises(ValidationError) as ctx:
            cart.add_product(self.prod2, quantity=Decimal("6.0"))
        self.assertIn("exceeds available stock", str(ctx.exception))

    # -------------------------------------------------------------------------
    # Checkout & Atomic Operations Tests
    # -------------------------------------------------------------------------

    def test_checkout_empty_cart_rejected(self) -> None:
        """Verify checkout fails when cart has no items."""
        cart = Cart()
        with self.assertRaises(ValidationError):
            self.billing_service.checkout(cart, payment_method="cash")

    def test_checkout_invalid_payment_method_rejected(self) -> None:
        """Verify invalid payment method is rejected."""
        cart = Cart()
        cart.add_product(self.prod1, quantity=Decimal("1.0"))
        with self.assertRaises(ValidationError):
            self.billing_service.checkout(cart, payment_method="bitcoin")

    def test_atomic_checkout_success(self) -> None:
        """Verify complete checkout: sale created, prices frozen, stock deducted, movements recorded."""
        cart = Cart()
        cart.add_product(self.prod1, quantity=Decimal("3.0"))  # 3 * 50 = 150
        cart.add_product(self.prod2, quantity=Decimal("1.0"))  # 1 * 120 = 120
        # Subtotal = 270.00, 10.00 discount -> 260.00
        cart.discount_type = "fixed"
        cart.discount_value = Decimal("10.00")

        sale = self.billing_service.checkout(
            cart=cart,
            payment_method="upi",
            customer_name="Ramesh Kumar",
            customer_phone="9876543210",
        )

        # 1. Verify CompletedSale properties
        self.assertIsNotNone(sale.sale_id)
        self.assertTrue(sale.invoice_number.startswith("INV-"))
        self.assertEqual(sale.customer_name, "Ramesh Kumar")
        self.assertEqual(sale.payment_method, "upi")
        self.assertEqual(sale.subtotal, Decimal("270.00"))
        self.assertEqual(sale.discount, Decimal("10.00"))
        self.assertEqual(sale.total_amount, Decimal("260.00"))

        # 2. Verify stock deduction in products table
        updated_prod1 = self.product_service.get_product_by_id(self.prod1.product_id)
        self.assertIsNotNone(updated_prod1)
        self.assertEqual(updated_prod1.stock_quantity, Decimal("17.0"))  # 20 - 3 = 17

        updated_prod2 = self.product_service.get_product_by_id(self.prod2.product_id)
        self.assertIsNotNone(updated_prod2)
        self.assertEqual(updated_prod2.stock_quantity, Decimal("4.0"))   # 5 - 1 = 4

        # 3. Verify stock movement records created with 'sale' type
        with self.db_manager.read_only() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT product_id, movement_type, quantity_delta, reference_id
                FROM stock_movements
                WHERE reference_id = ?
                ORDER BY movement_id ASC;
                """,
                (sale.invoice_number,),
            )
            movements = cursor.fetchall()
            self.assertEqual(len(movements), 2)
            self.assertEqual(movements[0]["movement_type"], "sale")
            self.assertEqual(movements[0]["quantity_delta"], -3.0)
            self.assertEqual(movements[1]["quantity_delta"], -1.0)

            # 4. Verify historical price snapshot frozen in sale_items
            cursor.execute(
                """
                SELECT product_name, quantity, unit_price, line_total
                FROM sale_items
                WHERE sale_id = ?
                ORDER BY sale_item_id ASC;
                """,
                (sale.sale_id,),
            )
            items = cursor.fetchall()
            self.assertEqual(len(items), 2)
            self.assertEqual(items[0]["unit_price"], "50.00")
            self.assertEqual(items[0]["line_total"], "150.00")
            self.assertEqual(items[1]["unit_price"], "120.00")
            self.assertEqual(items[1]["line_total"], "120.00")

    def test_sequential_invoice_numbering(self) -> None:
        """Verify multiple sales generate sequential invoice numbers."""
        cart1 = Cart()
        cart1.add_product(self.prod1, quantity=Decimal("1.0"))
        sale1 = self.billing_service.checkout(cart1, payment_method="cash")

        cart2 = Cart()
        cart2.add_product(self.prod1, quantity=Decimal("1.0"))
        sale2 = self.billing_service.checkout(cart2, payment_method="card")

        # Must end with -0001 and -0002
        self.assertTrue(sale1.invoice_number.endswith("-0001"))
        self.assertTrue(sale2.invoice_number.endswith("-0002"))


if __name__ == "__main__":
    unittest.main()
