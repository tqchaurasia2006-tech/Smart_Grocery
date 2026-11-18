"""Unit tests for Smart Grocery Inventory & Stock Management Service.

Verifies stock receiving, auditable physical count adjustments, stock movement
journaling, valuation calculations, and threshold evaluations.
"""

from decimal import Decimal
import os
from pathlib import Path
import sys
import tempfile
import unittest

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from database.connection import DatabaseManager
from database.repository import initialize_database
from modules.inventory_service import InventoryItem, InventoryService, StockMovement
from modules.product_service import ProductService, ValidationError


class TestInventoryService(unittest.TestCase):
    """Test suite for InventoryService business logic."""

    def setUp(self) -> None:
        """Create an isolated test database with fresh schema for each test."""
        self.temp_file = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.temp_file.close()
        self.db_path = Path(self.temp_file.name)
        self.db_manager = DatabaseManager(db_path=self.db_path)
        initialize_database(self.db_manager)

        self.product_service = ProductService(self.db_manager)
        self.inventory_service = InventoryService(self.db_manager)

        # Create baseline categories & test products
        categories = self.product_service.get_categories()
        cat_id = categories[0].category_id

        # Product 1: Initial stock = 10.0, min_stock = 5.0 (Healthy)
        self.prod1 = self.product_service.create_product(
            name="Sunflower Cooking Oil 1L",
            category_id=cat_id,
            purchase_price="120.00",
            selling_price="150.00",
            barcode="8901111111111",
            unit="liter",
            initial_stock="10.0",
            min_stock="5.0",
        )

        # Product 2: Initial stock = 2.0, min_stock = 5.0 (Low Stock)
        self.prod2 = self.product_service.create_product(
            name="Brown Basmati Rice 1kg",
            category_id=cat_id,
            purchase_price="90.00",
            selling_price="125.00",
            barcode="8902222222222",
            unit="kg",
            initial_stock="2.0",
            min_stock="5.0",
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
    # Receive Stock Tests
    # -------------------------------------------------------------------------

    def test_receive_stock_success(self) -> None:
        """Verify receiving stock increments current quantity and records a purchase movement."""
        updated_item = self.inventory_service.receive_stock(
            product_id=self.prod1.product_id,
            quantity="15.0",
            reference_id="PO-2026-001",
            reason="Fresh delivery from distributor",
        )

        # 10.0 + 15.0 = 25.0
        self.assertEqual(updated_item.stock_quantity, Decimal("25.0"))

        # Verify audit movement was created
        movements = self.inventory_service.get_stock_movements(product_id=self.prod1.product_id)
        latest_movement = movements[0]
        self.assertEqual(latest_movement.movement_type, "purchase")
        self.assertEqual(latest_movement.quantity_delta, Decimal("15.0"))
        self.assertEqual(latest_movement.previous_stock, Decimal("10.0"))
        self.assertEqual(latest_movement.new_stock, Decimal("25.0"))
        self.assertEqual(latest_movement.reference_id, "PO-2026-001")

    def test_receive_stock_rejects_negative_or_zero(self) -> None:
        """Verify receiving negative or zero quantity raises ValidationError."""
        with self.assertRaises(ValidationError):
            self.inventory_service.receive_stock(
                product_id=self.prod1.product_id,
                quantity="0.0",
            )

        with self.assertRaises(ValidationError):
            self.inventory_service.receive_stock(
                product_id=self.prod1.product_id,
                quantity="-5.0",
            )

    # -------------------------------------------------------------------------
    # Stock Adjustment Tests
    # -------------------------------------------------------------------------

    def test_adjust_stock_downward(self) -> None:
        """Verify downward adjustment (e.g. shrinkage/damage) computes negative delta and updates stock."""
        # Initial stock is 10.0; adjust down to 7.0 (delta = -3.0)
        updated_item = self.inventory_service.adjust_stock(
            product_id=self.prod1.product_id,
            new_quantity="7.0",
            reason="Damaged packaging during storage",
            reference_id="AUDIT-JAN-01",
        )

        self.assertEqual(updated_item.stock_quantity, Decimal("7.0"))

        movements = self.inventory_service.get_stock_movements(product_id=self.prod1.product_id)
        latest_movement = movements[0]
        self.assertEqual(latest_movement.movement_type, "adjustment")
        self.assertEqual(latest_movement.quantity_delta, Decimal("-3.0"))
        self.assertEqual(latest_movement.previous_stock, Decimal("10.0"))
        self.assertEqual(latest_movement.new_stock, Decimal("7.0"))

    def test_adjust_stock_upward(self) -> None:
        """Verify upward adjustment (e.g. unrecorded returns/found stock) computes positive delta."""
        # Initial stock is 2.0; adjust up to 6.0 (delta = +4.0)
        updated_item = self.inventory_service.adjust_stock(
            product_id=self.prod2.product_id,
            new_quantity="6.0",
            reason="Physical inventory reconciliation",
        )

        self.assertEqual(updated_item.stock_quantity, Decimal("6.0"))

        movements = self.inventory_service.get_stock_movements(product_id=self.prod2.product_id)
        latest_movement = movements[0]
        self.assertEqual(latest_movement.movement_type, "adjustment")
        self.assertEqual(latest_movement.quantity_delta, Decimal("4.0"))
        self.assertEqual(latest_movement.previous_stock, Decimal("2.0"))
        self.assertEqual(latest_movement.new_stock, Decimal("6.0"))

    def test_adjust_stock_rejects_negative_or_empty_reason(self) -> None:
        """Verify negative target stock or missing audit reason is rejected."""
        with self.assertRaises(ValidationError):
            self.inventory_service.adjust_stock(
                product_id=self.prod1.product_id,
                new_quantity="-1.0",
                reason="Invalid negative stock",
            )

        with self.assertRaises(ValidationError):
            self.inventory_service.adjust_stock(
                product_id=self.prod1.product_id,
                new_quantity="5.0",
                reason="   ",  # Blank reason
            )

    # -------------------------------------------------------------------------
    # Inventory Filtering & Valuation Tests
    # -------------------------------------------------------------------------

    def test_get_inventory_items_filtering(self) -> None:
        """Verify filtering items by low stock and healthy stock."""
        # prod1 has 10.0 > min 5.0 (healthy); prod2 has 2.0 <= min 5.0 (low stock)
        all_items = self.inventory_service.get_inventory_items(status_filter="all")
        self.assertEqual(len(all_items), 2)

        low_stock_items = self.inventory_service.get_inventory_items(status_filter="low_stock")
        self.assertEqual(len(low_stock_items), 1)
        self.assertEqual(low_stock_items[0].product_id, self.prod2.product_id)
        self.assertEqual(low_stock_items[0].stock_status, "low_stock")

        healthy_items = self.inventory_service.get_inventory_items(status_filter="healthy")
        self.assertEqual(len(healthy_items), 1)
        self.assertEqual(healthy_items[0].product_id, self.prod1.product_id)
        self.assertEqual(healthy_items[0].stock_status, "healthy")

    def test_inventory_summary_and_valuations(self) -> None:
        """Verify inventory summary counts and exact Decimal cost/retail valuations."""
        # Prod 1: 10 * 120.00 = 1200.00 cost; 10 * 150.00 = 1500.00 retail
        # Prod 2: 2 * 90.00 = 180.00 cost; 2 * 125.00 = 250.00 retail
        # Total cost = 1380.00; Total retail = 1750.00; Potential profit = 370.00
        summary = self.inventory_service.get_inventory_summary()

        self.assertEqual(summary["total_items"], 2)
        self.assertEqual(summary["low_stock_count"], 1)
        self.assertEqual(summary["out_of_stock_count"], 0)
        self.assertEqual(summary["total_cost_valuation"], Decimal("1380.00"))
        self.assertEqual(summary["total_retail_valuation"], Decimal("1750.00"))
        self.assertEqual(summary["potential_profit"], Decimal("370.00"))


if __name__ == "__main__":
    unittest.main()
