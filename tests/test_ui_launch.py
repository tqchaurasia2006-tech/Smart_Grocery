"""Automated diagnostic test for Smart Grocery UI launch, database, catalog, inventory, POS, and sales invoices.

Verifies that the PySide6 MainWindow initializes properly with an active SQLite database,
sidebar navigation switches between stacked pages, ProductsView, InventoryView, PosView, and SalesView render correctly,
and dashboard metric cards and invoice generators update dynamically.
"""

from decimal import Decimal
import os
from pathlib import Path
import sys
import tempfile
import unittest

# Ensure project root is in sys.path for direct test execution
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from PySide6.QtWidgets import QApplication

from database.connection import DatabaseManager
from database.repository import initialize_database
from ui.ai_view import AIForecastingView
from ui.inventory_view import AdjustStockDialog, InventoryView, ReceiveStockDialog
from ui.main_window import DashboardView, MainWindow, MetricCard, ModulePlaceholderWidget
from ui.pos_view import CheckoutSuccessDialog, PosView
from ui.products_view import ProductDialog, ProductsView
from ui.reports_view import ReportsView
from ui.sales_view import InvoicePreviewDialog, SalesView
from ui.settings_view import SettingsView


class TestSmartGroceryUI(unittest.TestCase):
    """Test suite for desktop shell, live database, catalog, inventory, POS, and sales invoices."""

    @classmethod
    def setUpClass(cls) -> None:
        """Initialize single QApplication instance for headless/desktop testing."""
        cls.app = QApplication.instance() or QApplication(sys.argv)

    def setUp(self) -> None:
        """Create a fresh isolated temporary database and MainWindow instance for each test."""
        self.temp_file = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.temp_file.close()
        self.db_path = Path(self.temp_file.name)
        self.db_manager = DatabaseManager(db_path=self.db_path)
        initialize_database(self.db_manager)

        self.window = MainWindow(db_manager=self.db_manager)

    def tearDown(self) -> None:
        """Cleanly close window and unlink test database artifacts."""
        self.window.close()
        for ext in ["", "-wal", "-shm"]:
            f = Path(str(self.db_path) + ext)
            if f.exists():
                try:
                    f.unlink()
                except OSError:
                    pass

    def test_window_title_and_dimensions(self) -> None:
        """Verify window title, minimum size and initial size."""
        self.assertEqual(self.window.windowTitle(), "Smart Grocery — Retail & POS Management")
        self.assertGreaterEqual(self.window.minimumWidth(), 1000)
        self.assertGreaterEqual(self.window.minimumHeight(), 650)
        self.assertEqual(self.window.width(), 1200)
        self.assertEqual(self.window.height(), 750)

    def test_sidebar_navigation_and_pages(self) -> None:
        """Verify that all 8 navigation buttons map to the stacked widget pages."""
        self.assertEqual(self.window.stacked_widget.count(), 8)
        self.assertEqual(len(self.window.nav_buttons), 8)

        # Initial page must be Dashboard (index 0)
        self.assertEqual(self.window.stacked_widget.currentIndex(), 0)
        self.assertIsInstance(self.window.stacked_widget.currentWidget(), DashboardView)

        # Page 1 must be ProductsView
        btn_products = self.window.nav_buttons[1]
        btn_products.click()
        self.assertEqual(self.window.stacked_widget.currentIndex(), 1)
        self.assertIsInstance(self.window.stacked_widget.currentWidget(), ProductsView)

        # Page 2 must be InventoryView
        btn_inventory = self.window.nav_buttons[2]
        btn_inventory.click()
        self.assertEqual(self.window.stacked_widget.currentIndex(), 2)
        self.assertIsInstance(self.window.stacked_widget.currentWidget(), InventoryView)

        # Page 3 must be PosView
        btn_pos = self.window.nav_buttons[3]
        btn_pos.click()
        self.assertEqual(self.window.stacked_widget.currentIndex(), 3)
        self.assertIsInstance(self.window.stacked_widget.currentWidget(), PosView)

        # Page 4 must be SalesView
        btn_sales = self.window.nav_buttons[4]
        btn_sales.click()
        self.assertEqual(self.window.stacked_widget.currentIndex(), 4)
        self.assertIsInstance(self.window.stacked_widget.currentWidget(), SalesView)

        # Page 5 must be ReportsView
        btn_reports = self.window.nav_buttons[5]
        btn_reports.click()
        self.assertEqual(self.window.stacked_widget.currentIndex(), 5)
        self.assertIsInstance(self.window.stacked_widget.currentWidget(), ReportsView)

        # Page 6 must be AIForecastingView
        btn_ai = self.window.nav_buttons[6]
        btn_ai.click()
        self.assertEqual(self.window.stacked_widget.currentIndex(), 6)
        self.assertIsInstance(self.window.stacked_widget.currentWidget(), AIForecastingView)

        # Page 7 must be SettingsView
        btn_settings = self.window.nav_buttons[7]
        btn_settings.click()
        self.assertEqual(self.window.stacked_widget.currentIndex(), 7)
        self.assertIsInstance(self.window.stacked_widget.currentWidget(), SettingsView)

    def test_dashboard_metric_cards_with_database(self) -> None:
        """Verify that dashboard displays live metrics populated from SQLite seed data."""
        dashboard = self.window.dashboard_view
        self.assertIsInstance(dashboard.card_products, MetricCard)
        self.assertIsInstance(dashboard.card_sales, MetricCard)
        self.assertIsInstance(dashboard.card_low_stock, MetricCard)
        self.assertIsInstance(dashboard.card_transactions, MetricCard)

        # In a fresh seeded database, active categories is 11, products is 0, sales is ₹ 0.00
        self.assertEqual(dashboard.card_products.value_label.text(), "0")
        self.assertIn("11 categories", dashboard.card_products.subtext_label.text())
        self.assertEqual(dashboard.card_products.badge_label.text(), "CATALOG")

    def test_products_view_catalog_integration(self) -> None:
        """Verify adding a product updates the catalog table and dashboard metrics."""
        products_view = self.window.products_view
        categories = self.window.product_service.get_categories()
        self.assertGreater(len(categories), 0)
        cat_id = categories[0].category_id

        # Create a product via service
        prod = self.window.product_service.create_product(
            name="Organic Rolled Oats 1kg",
            category_id=cat_id,
            purchase_price="180.00",
            selling_price="230.00",
            barcode="8901234432109",
            unit="pack",
            initial_stock="15.0",
            min_stock="5.0",
        )

        products_view.refresh_catalog()
        self.assertEqual(products_view.table.rowCount(), 1)

        # Check table contents
        id_item = products_view.table.item(0, 0)
        self.assertEqual(id_item.text(), str(prod.product_id))
        name_item = products_view.table.item(0, 2)
        self.assertEqual(name_item.text(), "Organic Rolled Oats 1kg")
        price_item = products_view.table.item(0, 6)
        self.assertEqual(price_item.text(), "230.00")

        # Test search filter
        products_view.search_input.setText("Oats")
        self.assertEqual(products_view.table.rowCount(), 1)

        products_view.search_input.setText("NonExistentItem")
        self.assertEqual(products_view.table.rowCount(), 0)

        products_view.search_input.clear()
        self.assertEqual(products_view.table.rowCount(), 1)

        # Verify dashboard reflects 1 active product
        self.window.dashboard_view.refresh_stats()
        self.assertEqual(self.window.dashboard_view.card_products.value_label.text(), "1")

    def test_inventory_view_and_receiving_stock(self) -> None:
        """Verify InventoryView reflects stock changes, low stock alerts, and audit logs."""
        inv_view = self.window.inventory_view
        categories = self.window.product_service.get_categories()
        cat_id = categories[0].category_id

        # 1. Create a low-stock product (stock 2.0 <= min 5.0)
        prod = self.window.product_service.create_product(
            name="Chana Dal 1kg",
            category_id=cat_id,
            purchase_price="75.00",
            selling_price="95.00",
            barcode="8908888777766",
            unit="kg",
            initial_stock="2.0",
            min_stock="5.0",
        )

        inv_view.refresh_inventory()
        self.assertEqual(inv_view.stock_table.rowCount(), 1)

        # Status item must indicate low stock
        status_item = inv_view.stock_table.item(0, 6)
        self.assertIn("Low Stock", status_item.text())

        # Dashboard must show 1 low stock alert
        self.window.dashboard_view.refresh_stats()
        self.assertEqual(self.window.dashboard_view.card_low_stock.value_label.text(), "1 Items")

        # 2. Receive 10.0 units of stock
        self.window.inventory_service.receive_stock(
            product_id=prod.product_id,
            quantity="10.0",
            reference_id="PO-TEST-100",
            reason="Supplier restocking",
        )

        inv_view.refresh_inventory()

        # Stock is now 12.0 > min 5.0 -> Healthy
        status_item_after = inv_view.stock_table.item(0, 6)
        self.assertEqual(status_item_after.text(), "Healthy")

        # Dashboard low stock alert must now be 0
        self.window.dashboard_view.refresh_stats()
        self.assertEqual(self.window.dashboard_view.card_low_stock.value_label.text(), "0 Items")

    def test_pos_view_checkout_integration(self) -> None:
        """Verify POS cart item addition, checkout, stock deduction, and live sales stats."""
        pos_view = self.window.pos_view
        categories = self.window.product_service.get_categories()
        cat_id = categories[0].category_id

        # Create product with 10 units @ ₹ 80.00
        prod = self.window.product_service.create_product(
            name="Darjeeling Tea 250g",
            category_id=cat_id,
            purchase_price="60.00",
            selling_price="80.00",
            barcode="8901234999999",
            unit="pack",
            initial_stock="10.0",
            min_stock="3.0",
        )

        # Add to cart via POS view barcode input
        pos_view.barcode_input.setText("8901234999999")
        pos_view.qty_spin.setValue(2.0)
        pos_view._on_barcode_entered()

        # Verify cart table has 1 item and subtotal is 160.00
        self.assertEqual(pos_view.cart_table.rowCount(), 1)
        self.assertEqual(pos_view.cart.subtotal, Decimal("160.00"))
        self.assertEqual(pos_view.cart.total_amount, Decimal("160.00"))

        # Complete checkout via service
        sale = self.window.billing_service.checkout(
            cart=pos_view.cart,
            payment_method="cash",
            customer_name="Anita Roy",
        )
        self.assertEqual(sale.total_amount, Decimal("160.00"))

        # Verify stock was deducted: 10 - 2 = 8
        updated_prod = self.window.product_service.get_product_by_id(prod.product_id)
        self.assertEqual(updated_prod.stock_quantity, Decimal("8.0"))

        # Verify dashboard reflects completed sale
        self.window.dashboard_view.refresh_stats()
        self.assertIn("160.00", self.window.dashboard_view.card_sales.value_label.text())
        self.assertEqual(self.window.dashboard_view.card_transactions.value_label.text(), "1 Bills")

    def test_global_barcode_scanner_event_handling(self) -> None:
        """Verify global barcode scanner listener intercepts scan from any screen and adds to cart."""
        categories = self.window.product_service.get_categories()
        cat_id = categories[0].category_id

        prod = self.window.product_service.create_product(
            name="Roasted Cashews 100g",
            category_id=cat_id,
            purchase_price="85.00",
            selling_price="110.00",
            barcode="8901234555555",
            unit="pack",
            initial_stock="12.0",
            min_stock="2.0",
        )

        # 1. Start on Dashboard (index 0)
        self.window.stacked_widget.setCurrentIndex(0)
        self.assertEqual(self.window.stacked_widget.currentIndex(), 0)

        # 2. Simulate hardware barcode scan
        self.window.scanner_listener.simulate_scan("8901234555555")

        # 3. MainWindow must automatically switch to POS (index 3)
        self.assertEqual(self.window.stacked_widget.currentIndex(), 3)

        # 4. Item must be in cart
        pos_view = self.window.pos_view
        self.assertEqual(len(pos_view.cart.items), 1)
        self.assertEqual(pos_view.cart.items[0].product_id, prod.product_id)
        self.assertEqual(pos_view.cart.items[0].quantity, Decimal("1.0"))
        self.assertEqual(pos_view.cart.total_amount, Decimal("110.00"))

    def test_sales_view_and_invoice_preview(self) -> None:
        """Verify completed sales appear in SalesView table and InvoicePreviewDialog opens."""
        sales_view = self.window.sales_view
        categories = self.window.product_service.get_categories()
        cat_id = categories[0].category_id

        prod = self.window.product_service.create_product(
            name="Pure Honey 500g",
            category_id=cat_id,
            purchase_price="150.00",
            selling_price="220.00",
            barcode="8901234112233",
            unit="bottle",
            initial_stock="15.0",
        )

        pos_view = self.window.pos_view
        pos_view.barcode_input.setText("8901234112233")
        pos_view.qty_spin.setValue(1.0)
        pos_view._on_barcode_entered()

        sale = self.window.billing_service.checkout(
            cart=pos_view.cart,
            payment_method="upi",
            customer_name="Vikram Seth",
        )

        # Refresh sales view
        sales_view.refresh_sales()
        self.assertEqual(sales_view.table.rowCount(), 1)

        inv_item = sales_view.table.item(0, 0)
        self.assertEqual(inv_item.text(), sale.invoice_number)

        # Test InvoicePreviewDialog
        dlg = InvoicePreviewDialog(
            invoice_number=sale.invoice_number,
            sales_service=sales_view.sales_service,
            invoice_generator=sales_view.invoice_gen,
            parent=self.window,
        )
        self.assertIsNotNone(dlg.sale_detail)
        self.assertEqual(len(dlg.sale_detail.items), 1)
        dlg.close()

    def test_reports_view_and_analytics(self) -> None:
        """Verify ReportsView renders all tabs, metric cards, charts, and recalculates on sales."""
        reports_view = self.window.reports_view

        # Verify 5 tabs
        self.assertEqual(reports_view.tabs.count(), 5)
        self.assertIn("Trends", reports_view.tabs.tabText(0))
        self.assertIn("Category", reports_view.tabs.tabText(1))
        self.assertIn("Products", reports_view.tabs.tabText(2))
        self.assertIn("Peak Hours", reports_view.tabs.tabText(3))
        self.assertIn("Payment", reports_view.tabs.tabText(4))

        # Check KPI card labels exist
        self.assertIsNotNone(reports_view.card_revenue.value_label)
        self.assertIsNotNone(reports_view.card_orders.value_label)
        self.assertIsNotNone(reports_view.card_aov.value_label)
        self.assertIsNotNone(reports_view.card_margin.value_label)
        self.assertIsNotNone(reports_view.card_items.value_label)

        # Create a product and perform POS checkout
        categories = self.window.product_service.get_categories()
        cat_id = categories[0].category_id

        self.window.product_service.create_product(
            name="Roasted Almonds 250g",
            category_id=cat_id,
            purchase_price="120.00",
            selling_price="180.00",
            barcode="8909999111222",
            unit="pack",
            initial_stock="20.0",
        )

        pos_view = self.window.pos_view
        pos_view.barcode_input.setText("8909999111222")
        pos_view.qty_spin.setValue(2.0)
        pos_view._on_barcode_entered()

        sale = self.window.billing_service.checkout(
            cart=pos_view.cart,
            payment_method="cash",
            customer_name="Pooja Rao",
        )

        # Trigger refresh on reports view
        reports_view.preset_combo.setCurrentText("Today")
        reports_view.refresh_analytics()

        # Check KPI cards updated
        self.assertEqual(reports_view.card_orders.value_label.text(), "1 Bills")
        self.assertIn("360.00", reports_view.card_revenue.value_label.text())

        # Check category table has 1 row
        self.assertEqual(reports_view.cat_table.rowCount(), 1)
        self.assertEqual(reports_view.cat_table.item(0, 0).text(), categories[0].name)

        # Check product performance table
        self.assertEqual(reports_view.prod_table.rowCount(), 1)
        self.assertEqual(reports_view.prod_table.item(0, 1).text(), "Roasted Almonds 250g")
        self.assertEqual(reports_view.prod_table.item(0, 3).text(), "2.00 pack")
        self.assertIn("360.00", reports_view.prod_table.item(0, 4).text())
        self.assertIn("240.00", reports_view.prod_table.item(0, 5).text())  # COGS: 2 * 120
        self.assertIn("120.00", reports_view.prod_table.item(0, 6).text())  # Profit: 360 - 240

        # Check payments table has cash tender
        self.assertEqual(reports_view.pay_table.rowCount(), 1)
        self.assertEqual(reports_view.pay_table.item(0, 0).text(), "CASH")
        self.assertEqual(reports_view.pay_table.item(0, 1).text(), "1")

    def test_ai_view_and_forecasting(self) -> None:
        """Verify AIForecastingView renders replenishment table, inspector, and assistant chat."""
        ai_view = self.window.ai_view

        # Check tabs
        self.assertEqual(ai_view.tabs.count(), 2)
        self.assertIn("Replenishment", ai_view.tabs.tabText(0))
        self.assertIn("Assistant", ai_view.tabs.tabText(1))

        # Check KPI cards exist
        self.assertIsNotNone(ai_view.card_urgent.value_label)
        self.assertIsNotNone(ai_view.card_budget.value_label)
        self.assertIsNotNone(ai_view.card_healthy.value_label)
        self.assertIsNotNone(ai_view.card_overstock.value_label)

        # Create an out-of-stock product
        categories = self.window.product_service.get_categories()
        cat_id = categories[0].category_id

        prod = self.window.product_service.create_product(
            name="Organic Ghee 500ml",
            category_id=cat_id,
            purchase_price="280.00",
            selling_price="350.00",
            barcode="8905555111222",
            unit="jar",
            initial_stock="0.0",
        )

        # Recalculate AI forecast
        ai_view.lead_time_spin.setValue(4)
        ai_view.refresh_forecasts()

        # Check table has at least 1 product
        self.assertGreaterEqual(ai_view.table.rowCount(), 1)

        # Check that selecting the row updates inspector
        ai_view.table.selectRow(0)
        self.assertIn("Ghee", ai_view.insp_title.text())
        self.assertIn("OUT OF STOCK", ai_view.insp_reasoning.text())

        # Test assistant chat interaction
        ai_view.chat_input.setText("How much did we sell today?")
        ai_view._handle_user_send()

        # Check chat layout has bubbles added (greeting + user msg + assistant msg = 3 layouts)
        self.assertGreaterEqual(ai_view.chat_layout.count(), 3)

    def test_settings_view_and_backup(self) -> None:
        """Verify SettingsView renders all 4 tabs, updates store profile, and creates backups."""
        settings_view = self.window.settings_view

        # Check tabs
        self.assertEqual(settings_view.tabs.count(), 4)
        self.assertIn("Store Profile", settings_view.tabs.tabText(0))
        self.assertIn("Backup", settings_view.tabs.tabText(1))
        self.assertIn("Security", settings_view.tabs.tabText(2))
        self.assertIn("System", settings_view.tabs.tabText(3))

        # Check default store name loaded
        self.assertEqual(settings_view.store_name_input.text(), "Smart Grocery Store")

        # Test updating store profile through UI
        settings_view.store_name_input.setText("Downtown Grocery Supermart")
        settings_view.currency_input.setText("₹")
        settings_view._on_save_store_profile(show_dialog=False)

        # Re-fetch from database to verify persistence
        with self.db_manager.read_only() as conn:
            cur = conn.cursor()
            cur.execute("SELECT value FROM app_settings WHERE key = 'store_name';")
            self.assertEqual(cur.fetchone()[0], "Downtown Grocery Supermart")

        # Test instant backup creation via UI
        settings_view._on_create_backup(show_dialog=False)
        self.assertGreaterEqual(settings_view.backup_table.rowCount(), 1)





if __name__ == "__main__":
    unittest.main()
