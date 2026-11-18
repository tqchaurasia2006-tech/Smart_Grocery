"""Unit tests for Smart Grocery Product & Category Service.

Verifies input validation, barcode uniqueness enforcement, exact Decimal prices,
soft deactivation, stock movement audit trail, and search filtering.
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
from modules.product_service import Category, Product, ProductService, ValidationError


class TestProductService(unittest.TestCase):
    """Test suite for ProductService business logic."""

    def setUp(self) -> None:
        """Create an isolated test database with fresh schema for each test."""
        self.temp_file = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.temp_file.close()
        self.db_path = Path(self.temp_file.name)
        self.db_manager = DatabaseManager(db_path=self.db_path)
        initialize_database(self.db_manager)
        self.service = ProductService(self.db_manager)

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
    # Category Tests
    # -------------------------------------------------------------------------

    def test_create_and_get_category(self) -> None:
        """Verify successful category creation and retrieval."""
        category = self.service.create_category(name="Organic Beverages", description="Cold-pressed organic juices")
        self.assertEqual(category.name, "Organic Beverages")
        self.assertTrue(category.is_active)

        categories = self.service.get_categories(active_only=True)
        names = [c.name for c in categories]
        self.assertIn("Organic Beverages", names)

    def test_duplicate_category_name_rejected(self) -> None:
        """Verify that duplicate category names raise ValidationError."""
        self.service.create_category(name="Herbal Teas")
        with self.assertRaises(ValidationError):
            self.service.create_category(name="Herbal Teas")

    def test_empty_category_name_rejected(self) -> None:
        """Verify that empty category name raises ValidationError."""
        with self.assertRaises(ValidationError):
            self.service.create_category(name="   ")

    def test_update_category(self) -> None:
        """Verify category name and description update."""
        cat = self.service.create_category(name="Breads")
        updated = self.service.update_category(
            category_id=cat.category_id,
            name="Artisan Breads",
            description="Sourdough and baguettes",
        )
        self.assertEqual(updated.name, "Artisan Breads")

    # -------------------------------------------------------------------------
    # Product Tests
    # -------------------------------------------------------------------------

    def test_create_product_success(self) -> None:
        """Verify valid product creation with Decimal pricing and initial stock."""
        categories = self.service.get_categories()
        cat_id = categories[0].category_id

        prod = self.service.create_product(
            name="Farm Fresh Whole Milk 1L",
            category_id=cat_id,
            purchase_price="55.00",
            selling_price="68.00",
            barcode="8901234567890",
            unit="liter",
            initial_stock="25.0",
            min_stock="5.0",
        )

        self.assertIsNotNone(prod.product_id)
        self.assertEqual(prod.name, "Farm Fresh Whole Milk 1L")
        self.assertEqual(prod.purchase_price, Decimal("55.00"))
        self.assertEqual(prod.selling_price, Decimal("68.00"))
        self.assertEqual(prod.stock_quantity, Decimal("25.0"))
        self.assertEqual(prod.min_stock, Decimal("5.0"))
        self.assertEqual(prod.margin_amount, Decimal("13.00"))
        self.assertFalse(prod.is_low_stock)

        # Verify initial stock movement was automatically audited
        with self.db_manager.read_only() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT movement_type, quantity_delta, new_stock FROM stock_movements WHERE product_id = ?;",
                (prod.product_id,),
            )
            movement = cursor.fetchone()
            self.assertIsNotNone(movement)
            self.assertEqual(movement["movement_type"], "initial")
            self.assertEqual(movement["quantity_delta"], 25.0)

    def test_barcode_uniqueness_enforced(self) -> None:
        """Verify that assigning an existing barcode to a new product raises ValidationError."""
        categories = self.service.get_categories()
        cat_id = categories[0].category_id

        self.service.create_product(
            name="Tea Powder 500g",
            category_id=cat_id,
            purchase_price="120.00",
            selling_price="150.00",
            barcode="8901111222333",
        )

        with self.assertRaises(ValidationError) as ctx:
            self.service.create_product(
                name="Green Tea 250g",
                category_id=cat_id,
                purchase_price="90.00",
                selling_price="120.00",
                barcode="8901111222333",
            )
        self.assertIn("already assigned", str(ctx.exception))

    def test_price_validation_negative_rejected(self) -> None:
        """Verify that negative prices or quantities are rejected."""
        categories = self.service.get_categories()
        cat_id = categories[0].category_id

        with self.assertRaises(ValidationError):
            self.service.create_product(
                name="Invalid Item",
                category_id=cat_id,
                purchase_price="-10.00",
                selling_price="20.00",
            )

        with self.assertRaises(ValidationError):
            self.service.create_product(
                name="Invalid Item",
                category_id=cat_id,
                purchase_price="10.00",
                selling_price="20.00",
                initial_stock="-5.0",
            )

    def test_update_product(self) -> None:
        """Verify editing product fields while maintaining unchanged current stock."""
        categories = self.service.get_categories()
        cat_id = categories[0].category_id

        prod = self.service.create_product(
            name="Original Biscuit",
            category_id=cat_id,
            purchase_price="20.00",
            selling_price="25.00",
            barcode="8909999888777",
            initial_stock="40.0",
        )

        updated = self.service.update_product(
            product_id=prod.product_id,
            name="Premium Butter Biscuit",
            category_id=cat_id,
            purchase_price="22.50",
            selling_price="30.00",
            barcode="8909999888777",  # Keeping same barcode is allowed
            min_stock="10.0",
        )

        self.assertEqual(updated.name, "Premium Butter Biscuit")
        self.assertEqual(updated.purchase_price, Decimal("22.50"))
        self.assertEqual(updated.selling_price, Decimal("30.00"))
        self.assertEqual(updated.stock_quantity, Decimal("40.0"))  # Stock unchanged
        self.assertEqual(updated.min_stock, Decimal("10.0"))

    def test_soft_deactivation_and_reactivation(self) -> None:
        """Verify soft deactivation preserves record and excludes it from active-only query."""
        categories = self.service.get_categories()
        cat_id = categories[0].category_id

        prod = self.service.create_product(
            name="Seasonal Jam",
            category_id=cat_id,
            purchase_price="80.00",
            selling_price="105.00",
        )

        # Soft deactivation
        success = self.service.deactivate_product(prod.product_id)
        self.assertTrue(success)

        # Active-only query must not return it
        active_products = self.service.get_products(active_only=True)
        self.assertNotIn(prod.product_id, [p.product_id for p in active_products])

        # All-products query must still include it
        all_products = self.service.get_products(active_only=False)
        self.assertIn(prod.product_id, [p.product_id for p in all_products])

        # Reactivation
        self.service.reactivate_product(prod.product_id)
        active_again = self.service.get_products(active_only=True)
        self.assertIn(prod.product_id, [p.product_id for p in active_again])

    def test_search_and_barcode_lookup(self) -> None:
        """Verify searching by partial name and exact barcode lookup."""
        categories = self.service.get_categories()
        cat_id = categories[0].category_id

        prod1 = self.service.create_product(
            name="Almond Milk 1L",
            category_id=cat_id,
            purchase_price="110.00",
            selling_price="140.00",
            barcode="8905555444333",
        )
        prod2 = self.service.create_product(
            name="Cashew Butter 200g",
            category_id=cat_id,
            purchase_price="200.00",
            selling_price="260.00",
            barcode="8907777666555",
        )

        # Search by partial name
        results = self.service.get_products(search_term="Almond")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].product_id, prod1.product_id)

        # Search by barcode string
        results_bc = self.service.get_products(search_term="777666")
        self.assertEqual(len(results_bc), 1)
        self.assertEqual(results_bc[0].product_id, prod2.product_id)

        # Direct barcode lookup
        found = self.service.get_product_by_barcode("8905555444333")
        self.assertIsNotNone(found)
        self.assertEqual(found.name, "Almond Milk 1L")

        not_found = self.service.get_product_by_barcode("0000000000000")
        self.assertIsNone(not_found)


if __name__ == "__main__":
    unittest.main()
