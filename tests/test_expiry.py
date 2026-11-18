"""Unit and integration tests for Product Expiry Date Management in Smart Grocery.

Verifies:
1. SQLite schema migration and indexing for expiry_date.
2. Product creation, editing, and clearing of expiry dates.
3. Accurate day calculations using live calendar dates.
4. All four business expiry statuses (Expired, Expires Today, Expiring Soon, Upcoming)
   including strict date boundary conditions.
5. Inventory service integration and stock movements preserving expiry information.
6. Product dialog UI controls, live status preview badges, and persistence.
7. Seamless POS product search, cart operations, and transaction checkout.
"""

from datetime import date, timedelta
from decimal import Decimal
import os
from pathlib import Path
import sys
import tempfile
import unittest

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from PySide6.QtCore import QDate
from PySide6.QtWidgets import QApplication

from database.connection import DatabaseManager
from database.repository import initialize_database
from modules.billing_service import BillingService, Cart
from modules.inventory_service import InventoryService
from modules.product_service import Product, ProductService, ValidationError
from ui.products_view import ProductDialog, ProductsView


class TestProductExpiryDateManagement(unittest.TestCase):
    """Test suite validating product expiry tracking, calculations, and UI behavior."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication(sys.argv)

    def setUp(self) -> None:
        self.temp_file = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.temp_file.close()
        self.db_path = Path(self.temp_file.name)
        self.db_manager = DatabaseManager(db_path=self.db_path)
        initialize_database(self.db_manager)

        self.prod_service = ProductService(self.db_manager)
        self.inv_service = InventoryService(self.db_manager)
        self.billing_service = BillingService(self.db_manager)

        categories = self.prod_service.get_categories()
        self.cat_id = categories[0].category_id

    def tearDown(self) -> None:
        for ext in ["", "-wal", "-shm"]:
            f = Path(str(self.db_path) + ext)
            if f.exists():
                try:
                    f.unlink()
                except OSError:
                    pass

    def test_database_schema_has_expiry_column_and_index(self) -> None:
        """Verify products table schema includes expiry_date column and dedicated index."""
        with self.db_manager.read_only() as conn:
            cursor = conn.cursor()
            cursor.execute("PRAGMA table_info(products);")
            columns = [row[1] for row in cursor.fetchall()]
            self.assertIn("expiry_date", columns)

            cursor.execute("PRAGMA index_list(products);")
            indexes = [row[1] for row in cursor.fetchall()]
            self.assertIn("idx_products_expiry", indexes)

    def test_create_product_with_expiry_date(self) -> None:
        """Verify creating a product with an expiry date stores and retrieves it correctly."""
        target_expiry = (date.today() + timedelta(days=30)).isoformat()
        prod = self.prod_service.create_product(
            name="Organic Greek Yogurt 400g",
            category_id=self.cat_id,
            purchase_price="85.00",
            selling_price="110.00",
            barcode="8901230001111",
            unit="pack",
            initial_stock="20.0",
            min_stock="5.0",
            expiry_date=target_expiry,
        )

        self.assertEqual(prod.expiry_date, target_expiry)
        self.assertEqual(prod.days_until_expiry, 30)
        self.assertEqual(prod.expiry_status, "Upcoming")
        self.assertIn("Upcoming (30d)", prod.expiry_display_text)
        self.assertEqual(prod.expiry_color, "#059669")

        # Verify retrieval via get_product_by_id
        fetched = self.prod_service.get_product_by_id(prod.product_id)
        self.assertIsNotNone(fetched)
        self.assertEqual(fetched.expiry_date, target_expiry)

        # Verify retrieval via barcode lookup
        by_bc = self.prod_service.get_product_by_barcode("8901230001111")
        self.assertIsNotNone(by_bc)
        self.assertEqual(by_bc.expiry_date, target_expiry)

    def test_create_product_without_expiry_date(self) -> None:
        """Verify non-perishable products without expiry date function normally."""
        prod = self.prod_service.create_product(
            name="Stainless Steel Kitchen Scrubber",
            category_id=self.cat_id,
            purchase_price="15.00",
            selling_price="25.00",
            barcode="8901230002222",
            unit="pcs",
            initial_stock="50.0",
            min_stock="10.0",
            expiry_date=None,
        )

        self.assertIsNone(prod.expiry_date)
        self.assertIsNone(prod.days_until_expiry)
        self.assertIsNone(prod.expiry_status)
        self.assertEqual(prod.expiry_display_text, "—")
        self.assertEqual(prod.expiry_color, "#94A3B8")

    def test_update_product_modify_and_clear_expiry(self) -> None:
        """Verify updating expiry date and clearing expiry to None (blank)."""
        initial_exp = (date.today() + timedelta(days=15)).isoformat()
        prod = self.prod_service.create_product(
            name="Almond Milk 1L",
            category_id=self.cat_id,
            purchase_price="120.00",
            selling_price="160.00",
            barcode="8901230003333",
            expiry_date=initial_exp,
        )
        self.assertEqual(prod.expiry_date, initial_exp)

        # Update to new expiry date
        updated_exp = (date.today() + timedelta(days=45)).isoformat()
        updated = self.prod_service.update_product(
            product_id=prod.product_id,
            name=prod.name,
            category_id=prod.category_id,
            purchase_price=prod.purchase_price,
            selling_price=prod.selling_price,
            barcode=prod.barcode,
            unit=prod.unit,
            min_stock=prod.min_stock,
            expiry_date=updated_exp,
        )
        self.assertEqual(updated.expiry_date, updated_exp)
        self.assertEqual(updated.days_until_expiry, 45)

        # Clear expiry date to None (blank)
        cleared = self.prod_service.update_product(
            product_id=prod.product_id,
            name=prod.name,
            category_id=prod.category_id,
            purchase_price=prod.purchase_price,
            selling_price=prod.selling_price,
            barcode=prod.barcode,
            unit=prod.unit,
            min_stock=prod.min_stock,
            expiry_date=None,
        )
        self.assertIsNone(cleared.expiry_date)
        self.assertIsNone(cleared.days_until_expiry)
        self.assertIsNone(cleared.expiry_status)

    def test_all_four_expiry_statuses_and_boundary_cases(self) -> None:
        """Verify exact classification for Expired, Expires Today, Expiring Soon, and Upcoming."""
        today = date.today()

        # 1. Expired (past dates: -10 days, -1 day)
        p_past10 = Product(
            product_id=1, name="Test", category_id=1, category_name="Cat", barcode=None,
            purchase_price=Decimal("10"), selling_price=Decimal("15"), unit="pcs",
            stock_quantity=Decimal("10"), min_stock=Decimal("5"), is_active=True,
            expiry_date=(today - timedelta(days=10)).isoformat(),
        )
        self.assertEqual(p_past10.days_until_expiry, -10)
        self.assertEqual(p_past10.expiry_status, "Expired")
        self.assertEqual(p_past10.expiry_display_text, "Expired (10d ago)")
        self.assertEqual(p_past10.expiry_color, "#DC2626")

        p_yesterday = Product(
            product_id=2, name="Test", category_id=1, category_name="Cat", barcode=None,
            purchase_price=Decimal("10"), selling_price=Decimal("15"), unit="pcs",
            stock_quantity=Decimal("10"), min_stock=Decimal("5"), is_active=True,
            expiry_date=(today - timedelta(days=1)).isoformat(),
        )
        self.assertEqual(p_yesterday.days_until_expiry, -1)
        self.assertEqual(p_yesterday.expiry_status, "Expired")
        self.assertEqual(p_yesterday.expiry_display_text, "Expired (1d ago)")

        # 2. Expires Today (boundary: days == 0)
        p_today = Product(
            product_id=3, name="Test", category_id=1, category_name="Cat", barcode=None,
            purchase_price=Decimal("10"), selling_price=Decimal("15"), unit="pcs",
            stock_quantity=Decimal("10"), min_stock=Decimal("5"), is_active=True,
            expiry_date=today.isoformat(),
        )
        self.assertEqual(p_today.days_until_expiry, 0)
        self.assertEqual(p_today.expiry_status, "Expires Today")
        self.assertEqual(p_today.expiry_display_text, "Expires Today (0d)")
        self.assertEqual(p_today.expiry_color, "#EA580C")

        # 3. Expiring Soon (boundary: 1 <= days <= 7)
        p_tomorrow = Product(
            product_id=4, name="Test", category_id=1, category_name="Cat", barcode=None,
            purchase_price=Decimal("10"), selling_price=Decimal("15"), unit="pcs",
            stock_quantity=Decimal("10"), min_stock=Decimal("5"), is_active=True,
            expiry_date=(today + timedelta(days=1)).isoformat(),
        )
        self.assertEqual(p_tomorrow.days_until_expiry, 1)
        self.assertEqual(p_tomorrow.expiry_status, "Expiring Soon")
        self.assertEqual(p_tomorrow.expiry_display_text, "Expiring Soon (1d)")
        self.assertEqual(p_tomorrow.expiry_color, "#D97706")

        p_day7 = Product(
            product_id=5, name="Test", category_id=1, category_name="Cat", barcode=None,
            purchase_price=Decimal("10"), selling_price=Decimal("15"), unit="pcs",
            stock_quantity=Decimal("10"), min_stock=Decimal("5"), is_active=True,
            expiry_date=(today + timedelta(days=7)).isoformat(),
        )
        self.assertEqual(p_day7.days_until_expiry, 7)
        self.assertEqual(p_day7.expiry_status, "Expiring Soon")
        self.assertEqual(p_day7.expiry_display_text, "Expiring Soon (7d)")

        # 4. Upcoming (boundary: days > 7)
        p_day8 = Product(
            product_id=6, name="Test", category_id=1, category_name="Cat", barcode=None,
            purchase_price=Decimal("10"), selling_price=Decimal("15"), unit="pcs",
            stock_quantity=Decimal("10"), min_stock=Decimal("5"), is_active=True,
            expiry_date=(today + timedelta(days=8)).isoformat(),
        )
        self.assertEqual(p_day8.days_until_expiry, 8)
        self.assertEqual(p_day8.expiry_status, "Upcoming")
        self.assertEqual(p_day8.expiry_display_text, "Upcoming (8d)")
        self.assertEqual(p_day8.expiry_color, "#059669")

        p_day60 = Product(
            product_id=7, name="Test", category_id=1, category_name="Cat", barcode=None,
            purchase_price=Decimal("10"), selling_price=Decimal("15"), unit="pcs",
            stock_quantity=Decimal("10"), min_stock=Decimal("5"), is_active=True,
            expiry_date=(today + timedelta(days=60)).isoformat(),
        )
        self.assertEqual(p_day60.days_until_expiry, 60)
        self.assertEqual(p_day60.expiry_status, "Upcoming")

    def test_inventory_service_displays_expiry_and_preserves_on_adjustments(self) -> None:
        """Verify InventoryService integrates expiry tracking across queries, receiving, and adjustments."""
        exp_date = (date.today() + timedelta(days=5)).isoformat()
        prod = self.prod_service.create_product(
            name="Organic Butter 500g",
            category_id=self.cat_id,
            purchase_price="220.00",
            selling_price="260.00",
            barcode="8901230004444",
            initial_stock="15.0",
            expiry_date=exp_date,
        )

        # Check inventory items listing
        items = self.inv_service.get_inventory_items()
        item = next((i for i in items if i.product_id == prod.product_id), None)
        self.assertIsNotNone(item)
        self.assertEqual(item.expiry_date, exp_date)
        self.assertEqual(item.expiry_status, "Expiring Soon")

        # Receive stock and verify expiry preserved
        received = self.inv_service.receive_stock(
            product_id=prod.product_id,
            quantity="10.0",
            reference_id="BATCH-001",
        )
        self.assertEqual(received.expiry_date, exp_date)
        self.assertEqual(received.stock_quantity, Decimal("25.0"))

        # Reconcile stock and verify expiry preserved
        adjusted = self.inv_service.adjust_stock(
            product_id=prod.product_id,
            new_quantity="24.0",
            reason="1 damaged container",
        )
        self.assertEqual(adjusted.expiry_date, exp_date)
        self.assertEqual(adjusted.stock_quantity, Decimal("24.0"))

    def test_product_dialog_ui_live_preview_and_persistence(self) -> None:
        """Verify ProductDialog UI toggles expiry date and calculates live status preview."""
        dlg = ProductDialog(self.prod_service)
        self.assertFalse(dlg.has_expiry_check.isChecked())
        self.assertFalse(dlg.expiry_date_edit.isEnabled())
        self.assertIn("No expiry date set", dlg.expiry_preview_label.text())

        # Toggle expiry tracking ON
        dlg.has_expiry_check.setChecked(True)
        self.assertTrue(dlg.expiry_date_edit.isEnabled())

        # Set date to today + 3 days (Expiring Soon)
        qdate_soon = QDate.currentDate().addDays(3)
        dlg.expiry_date_edit.setDate(qdate_soon)
        self.assertIn("Expiring Soon", dlg.expiry_preview_label.text())

        # Set date to today + 20 days (Upcoming)
        qdate_upcoming = QDate.currentDate().addDays(20)
        dlg.expiry_date_edit.setDate(qdate_upcoming)
        self.assertIn("Upcoming", dlg.expiry_preview_label.text())

        # Set date to past date (Expired)
        qdate_past = QDate.currentDate().addDays(-5)
        dlg.expiry_date_edit.setDate(qdate_past)
        self.assertIn("Expired", dlg.expiry_preview_label.text())

        # Populate with existing product having expiry
        existing_exp = (date.today() + timedelta(days=12)).isoformat()
        prod = self.prod_service.create_product(
            name="Cheddar Cheese 200g",
            category_id=self.cat_id,
            purchase_price="150.00",
            selling_price="190.00",
            barcode="8901230005555",
            expiry_date=existing_exp,
        )
        edit_dlg = ProductDialog(self.prod_service, product=prod)
        self.assertTrue(edit_dlg.has_expiry_check.isChecked())
        self.assertEqual(edit_dlg.expiry_date_edit.date().toString("yyyy-MM-dd"), existing_exp)
        self.assertIn("Upcoming", edit_dlg.expiry_preview_label.text())

        # Close dialogs
        dlg.close()
        edit_dlg.close()

    def test_products_view_table_renders_expiry_column(self) -> None:
        """Verify ProductsView table column 9 renders expiry status and tooltips."""
        exp_soon = (date.today() + timedelta(days=2)).isoformat()
        self.prod_service.create_product(
            name="Fresh Cream 250ml",
            category_id=self.cat_id,
            purchase_price="60.00",
            selling_price="80.00",
            barcode="8901230006666",
            expiry_date=exp_soon,
        )

        view = ProductsView(self.prod_service)
        view.resize(1200, 700)
        view.show()
        QApplication.processEvents()

        # Column 9 is Expiry Date
        self.assertEqual(view.table.columnCount(), 12)
        self.assertEqual(view.table.horizontalHeaderItem(9).text(), "Expiry Date")

        # Find row for Fresh Cream
        found_row = None
        for r in range(view.table.rowCount()):
            if "Fresh Cream" in view.table.item(r, 2).text():
                found_row = r
                break

        self.assertIsNotNone(found_row)
        exp_cell = view.table.item(found_row, 9)
        self.assertIn("Expiring Soon", exp_cell.text())
        self.assertIn("Days Remaining", exp_cell.toolTip())
        view.close()

    def test_pos_search_and_billing_preserves_expiry_and_completes_sale(self) -> None:
        """Verify POS search and atomic checkout operate smoothly with expiry-tracked items."""
        exp_date = (date.today() + timedelta(days=14)).isoformat()
        prod = self.prod_service.create_product(
            name="Brown Bread 400g",
            category_id=self.cat_id,
            purchase_price="35.00",
            selling_price="50.00",
            barcode="8901230007777",
            initial_stock="25.0",
            expiry_date=exp_date,
        )

        # Verify POS search strictly matches barcode and name, returning expiry_date
        results = self.prod_service.search_pos_products("8901230007777")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].product_id, prod.product_id)
        self.assertEqual(results[0].expiry_date, exp_date)

        # Add to cart and complete sale
        cart = Cart()
        cart.add_product(prod, quantity=Decimal("2.0"))
        self.assertEqual(cart.total_amount, Decimal("100.00"))

        sale = self.billing_service.checkout(
            cart=cart,
            user_id=1,
            payment_method="cash",
            customer_name="John Doe",
            customer_phone="9876543210",
        )
        self.assertIsNotNone(sale.sale_id)
        self.assertEqual(sale.total_amount, Decimal("100.00"))

        # Verify stock decremented properly while expiry remains intact
        updated_prod = self.prod_service.get_product_by_id(prod.product_id)
        self.assertEqual(updated_prod.stock_quantity, Decimal("23.0"))
        self.assertEqual(updated_prod.expiry_date, exp_date)


if __name__ == "__main__":
    unittest.main()
