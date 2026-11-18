"""Unit and integration tests for AI Demand Forecasting & Assistant in Smart Grocery.

Verifies moving-average consumption calculations, scikit-learn linear trend slope,
safety-stock formulas, stockout risk classification, 7-day forward projections,
and offline natural language shop-owner assistant intent handling.
"""

from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
import sys
import tempfile
import unittest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ai.assistant_service import ShopOwnerAssistant
from ai.forecasting_service import (
    DemandForecastingService,
    StockRiskLevel,
)
from database.connection import DatabaseManager
from database.schema import initialize_schema
from database.seed import seed_database


class TestAIForecastingAndAssistant(unittest.TestCase):
    """Test suite for predictive demand models, safety stock, and offline assistant."""

    def setUp(self) -> None:
        self.temp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.temp_db.close()
        self.db_path = Path(self.temp_db.name)

        self.db_manager = DatabaseManager(self.db_path)
        with self.db_manager.transaction() as conn:
            initialize_schema(conn)
            seed_database(conn)

        self.forecasting_service = DemandForecastingService(self.db_manager)
        self.assistant = ShopOwnerAssistant(self.db_manager)
        self._populate_test_catalog_and_sales()

    def tearDown(self) -> None:
        if self.db_path.exists():
            try:
                self.db_path.unlink()
            except PermissionError:
                pass

    def _populate_test_catalog_and_sales(self) -> None:
        """Seed products with various stock levels and daily sales patterns."""
        with self.db_manager.transaction() as conn:
            cur = conn.cursor()

            # Insert 4 test products in Category 1 (Dairy) and Category 2 (Grains)
            # Product 1: High demand item (Basmati Rice), low stock (3.0 kg, min 10) -> CRITICAL
            cur.execute(
                """
                INSERT INTO products (name, category_id, barcode, purchase_price, selling_price, unit, stock_quantity, min_stock)
                VALUES ('Basmati Rice 1kg', 2, '8901001', '80.00', '110.00', 'kg', 3.0, 10.0);
                """
            )
            self.prod_rice_id = cur.lastrowid

            # Product 2: Out of stock item (Wheat Atta), stock = 0 -> OUT_OF_STOCK
            cur.execute(
                """
                INSERT INTO products (name, category_id, barcode, purchase_price, selling_price, unit, stock_quantity, min_stock)
                VALUES ('Wheat Flour 5kg', 2, '8901002', '160.00', '220.00', 'pack', 0.0, 5.0);
                """
            )
            self.prod_atta_id = cur.lastrowid

            # Product 3: Healthy stock item (Fresh Milk 1L), stock = 15.0 L, sells ~1L/day -> OPTIMAL
            cur.execute(
                """
                INSERT INTO products (name, category_id, barcode, purchase_price, selling_price, unit, stock_quantity, min_stock)
                VALUES ('Fresh Cow Milk 1L', 1, '8901003', '45.00', '60.00', 'L', 15.0, 5.0);
                """
            )
            self.prod_milk_id = cur.lastrowid

            # Product 4: Overstocked item (Turmeric Powder), stock = 200.0 packs, sells 0.1/day -> OVERSTOCKED
            cur.execute(
                """
                INSERT INTO products (name, category_id, barcode, purchase_price, selling_price, unit, stock_quantity, min_stock)
                VALUES ('Pure Turmeric 100g', 2, '8901004', '20.00', '35.00', 'pack', 200.0, 5.0);
                """
            )
            self.prod_haldi_id = cur.lastrowid

            # Generate accelerating sales for Basmati Rice over the past 5 days:
            # Days ago: 5 (2kg), 4 (3kg), 3 (4kg), 2 (5kg), 1 (6kg)
            for days_ago, qty in [(5, 2.0), (4, 3.0), (3, 4.0), (2, 5.0), (1, 6.0)]:
                dt = (datetime.now() - timedelta(days=days_ago)).strftime("%Y-%m-%d 11:00:00")
                line_total = str(round(qty * 110.0, 2))
                cur.execute(
                    """
                    INSERT INTO sales (invoice_number, user_id, customer_name, subtotal, discount, tax, total_amount, payment_method, created_at)
                    VALUES (?, 1, 'Test Customer', ?, '0.00', '0.00', ?, 'cash', ?);
                    """,
                    (f"INV-TEST-{days_ago}", line_total, line_total, dt),
                )
                s_id = cur.lastrowid
                cur.execute(
                    """
                    INSERT INTO sale_items (sale_id, product_id, product_name, quantity, unit_price, line_total)
                    VALUES (?, ?, 'Basmati Rice 1kg', ?, '110.00', ?);
                    """,
                    (s_id, self.prod_rice_id, qty, line_total),
                )

            # Insert steady sales for Fresh Milk: 2L/day over the last 8 days
            for days_ago in range(8):
                dt_m = (datetime.now() - timedelta(days=days_ago)).strftime("%Y-%m-%d 09:30:00")
                cur.execute(
                    """
                    INSERT INTO sales (invoice_number, user_id, customer_name, subtotal, discount, tax, total_amount, payment_method, created_at)
                    VALUES (?, 1, 'Regular Customer', '120.00', '0.00', '0.00', '120.00', 'upi', ?);
                    """,
                    (f"INV-MILK-{days_ago}", dt_m),
                )
                s_id = cur.lastrowid
                cur.execute(
                    """
                    INSERT INTO sale_items (sale_id, product_id, product_name, quantity, unit_price, line_total)
                    VALUES (?, ?, 'Fresh Cow Milk 1L', 2.0, '60.00', '120.00');
                    """,
                    (s_id, self.prod_milk_id),
                )

    def test_out_of_stock_product_forecast(self) -> None:
        """Verify out-of-stock product receives OUT_OF_STOCK classification and reorder recommendation."""
        fc = self.forecasting_service.analyze_product_demand(self.prod_atta_id, lead_time_days=3)
        self.assertIsNotNone(fc)
        self.assertEqual(fc.risk_level, StockRiskLevel.OUT_OF_STOCK)
        self.assertEqual(fc.current_stock, Decimal("0.00"))
        self.assertGreater(fc.suggested_reorder_qty, Decimal("0.00"))
        self.assertGreater(fc.estimated_reorder_cost, Decimal("0.00"))
        self.assertIn("out of stock", fc.ai_reasoning.lower())

    def test_accelerating_demand_and_regression_trend(self) -> None:
        """Verify scikit-learn LinearRegression detects positive trend and calculates safety stock."""
        fc = self.forecasting_service.analyze_product_demand(self.prod_rice_id, lead_time_days=3)
        self.assertIsNotNone(fc)

        # Sales were 2, 3, 4, 5, 6 -> positive slope
        self.assertGreater(fc.sales_trend_slope, 0.0)
        self.assertEqual(fc.trend_direction, "accelerating")
        self.assertGreater(fc.avg_daily_sales, Decimal("0.00"))

        # Current stock is 3.0 kg. Average daily consumption is > 0.6 kg/day.
        # Days left will be less than lead time (3 days) -> Critical or Reorder Needed
        self.assertIn(fc.risk_level, (StockRiskLevel.CRITICAL, StockRiskLevel.REORDER_NOW))
        self.assertIsNotNone(fc.days_of_stock_left)
        self.assertGreater(fc.reorder_point, Decimal("0.00"))
        self.assertGreater(fc.suggested_reorder_qty, Decimal("0.00"))

    def test_overstocked_item_classification(self) -> None:
        """Verify items with huge inventory relative to sales are flagged as OVERSTOCKED."""
        # Insert 1 single sale for turmeric 10 days ago (0.5 pack)
        dt = (datetime.now() - timedelta(days=10)).strftime("%Y-%m-%d 12:00:00")
        with self.db_manager.transaction() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO sales (invoice_number, user_id, subtotal, discount, tax, total_amount, payment_method, created_at)
                VALUES ('INV-HALDI', 1, '17.50', '0.00', '0.00', '17.50', 'cash', ?);
                """,
                (dt,),
            )
            s_id = cur.lastrowid
            cur.execute(
                """
                INSERT INTO sale_items (sale_id, product_id, product_name, quantity, unit_price, line_total)
                VALUES (?, ?, 'Pure Turmeric 100g', 0.5, '35.00', '17.50');
                """,
                (s_id, self.prod_haldi_id),
            )

        fc = self.forecasting_service.analyze_product_demand(self.prod_haldi_id, lead_time_days=3)
        self.assertIsNotNone(fc)
        self.assertEqual(fc.risk_level, StockRiskLevel.OVERSTOCKED)
        self.assertEqual(fc.suggested_reorder_qty, Decimal("0.00"))
        self.assertEqual(fc.estimated_reorder_cost, Decimal("0.00"))

    def test_optimal_healthy_stock(self) -> None:
        """Verify products with ample buffer are categorized as OPTIMAL."""
        fc = self.forecasting_service.analyze_product_demand(self.prod_milk_id, lead_time_days=3)
        self.assertIsNotNone(fc)
        self.assertEqual(fc.risk_level, StockRiskLevel.OPTIMAL)
        self.assertEqual(fc.suggested_reorder_qty, Decimal("0.00"))

    def test_forward_projection_structure(self) -> None:
        """Verify 7-day forward demand projection generates continuous date/value arrays."""
        data = self.forecasting_service.get_forward_projection_data(self.prod_rice_id, days_ahead=7)
        self.assertIn("hist_dates", data)
        self.assertIn("hist_values", data)
        self.assertIn("proj_dates", data)
        self.assertIn("proj_values", data)
        self.assertEqual(len(data["proj_dates"]), 7)
        self.assertEqual(len(data["proj_values"]), 7)

    def test_forecasting_kpis(self) -> None:
        """Verify summary KPI totals across catalog."""
        kpis = self.forecasting_service.get_forecasting_kpis(lead_time_days=3)
        self.assertEqual(kpis.total_analyzed, 4)
        self.assertEqual(kpis.out_of_stock_count, 1)  # Atta
        self.assertGreaterEqual(kpis.critical_count + kpis.reorder_needed_count, 1)  # Rice
        self.assertGreater(kpis.total_reorder_investment, Decimal("0.00"))

    def test_assistant_query_handling(self) -> None:
        """Verify offline natural language assistant handles diverse grocery store questions."""
        # 1. Help
        resp_help = self.assistant.ask("What can you do?")
        self.assertIn("Smart Grocery AI Assistant", resp_help.text)

        # 2. Today's sales
        resp_sales = self.assistant.ask("How much did we sell today?")
        self.assertIn("Today's Sales", resp_sales.text)
        self.assertIn("120.00", resp_sales.text)  # Today's milk sale

        # 3. Out of stock inquiry
        resp_oos = self.assistant.ask("Show out of stock items")
        self.assertIn("Wheat Flour", resp_oos.text)

        # 4. Low stock inquiry
        resp_low = self.assistant.ask("Which items are running low?")
        self.assertTrue(len(resp_low.text) > 20)

        # 5. Product specific lookup
        resp_rice = self.assistant.ask("What is the stock of Basmati Rice?")
        self.assertIn("Basmati Rice", resp_rice.text)
        self.assertIn("3", resp_rice.text)

        # 6. Reorder advice
        resp_reorder = self.assistant.ask("What should I reorder today?")
        self.assertIn("Replenishment", resp_reorder.text)
        self.assertIn("Safety Protocol", resp_reorder.text)

        # 7. Inventory valuation
        resp_val = self.assistant.ask("What is our total stock valuation?")
        self.assertIn("Asset Cost Value", resp_val.text)

        # 8. Fallback
        resp_unknown = self.assistant.ask("Tell me a bedtime story about elephants")
        self.assertIn("I understood your query", resp_unknown.text)
        self.assertTrue(len(resp_unknown.suggested_followups) > 0)


if __name__ == "__main__":
    unittest.main()
