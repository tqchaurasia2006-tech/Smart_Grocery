"""Unit and integration tests for SalesAnalyticsService in Smart Grocery.

Verifies turnover aggregations, time-series daily sales trends, category
share calculations, product performance rankings, CSV ledger exports via Pandas,
and executive PDF report builds via ReportLab.
"""

from datetime import date, datetime, timedelta
from decimal import Decimal
import os
from pathlib import Path
import sys
import tempfile
import unittest

# Ensure project root is on sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from database.connection import DatabaseManager
from database.schema import initialize_schema
from database.seed import seed_database
from reports.analytics_service import (
    CategoryPerformance,
    DailyTrendPoint,
    HourlyTrafficPoint,
    PaymentBreakdown,
    ProductSalesPerformance,
    SalesAnalyticsService,
    TurnoverSummary,
)


class TestSalesAnalyticsService(unittest.TestCase):
    """Test suite for analytics calculations, aggregations, and file exports."""

    def setUp(self) -> None:
        self.temp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.temp_db.close()
        self.db_path = Path(self.temp_db.name)

        self.db_manager = DatabaseManager(self.db_path)
        with self.db_manager.transaction() as conn:
            initialize_schema(conn)
            seed_database(conn)

        self.analytics_service = SalesAnalyticsService(self.db_manager)
        self._populate_test_sales()

    def tearDown(self) -> None:
        if self.db_path.exists():
            try:
                self.db_path.unlink()
            except PermissionError:
                pass

    def _populate_test_sales(self) -> None:
        """Seed a controlled set of sales across multiple categories and dates."""
        with self.db_manager.transaction() as conn:
            cur = conn.cursor()

            # Insert 3 test products across 2 categories
            # Category 2 = Grains, Rice & Flour, Category 1 = Dairy & Eggs
            cur.execute(
                """
                INSERT INTO products (name, category_id, barcode, purchase_price, selling_price, unit, stock_quantity, min_stock)
                VALUES 
                    ('Basmati Premium Rice 1kg', 2, '8901234567890', '80.00', '110.00', 'kg', 100.0, 10.0),
                    ('Organic Whole Wheat Atta 5kg', 2, '8901234567891', '160.00', '220.00', 'kg', 80.0, 10.0),
                    ('Fresh Farm Milk 1L', 1, '8901234567892', '45.00', '60.00', 'L', 50.0, 10.0);
                """
            )
            cur.execute("SELECT product_id, name FROM products WHERE barcode LIKE '890123456789%';")
            prod_map = {row["name"]: row["product_id"] for row in cur.fetchall()}

            # Sale 1: Yesterday, Cash, Basmati Rice (2 kg) + Milk (3 L)
            # Rice: 2 * 110 = 220, Milk: 3 * 60 = 180. Subtotal: 400. Discount: 20. Total: 380.
            yesterday_dt = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d 10:15:00")
            cur.execute(
                """
                INSERT INTO sales (invoice_number, user_id, customer_name, customer_phone, subtotal, discount, tax, total_amount, payment_method, created_at)
                VALUES ('INV-TEST-0001', 1, 'Ramesh Kumar', '9876543210', '400.00', '20.00', '0.00', '380.00', 'cash', ?);
                """,
                (yesterday_dt,),
            )
            sale1_id = cur.lastrowid
            cur.execute(
                """
                INSERT INTO sale_items (sale_id, product_id, product_name, quantity, unit_price, line_total)
                VALUES 
                    (?, ?, 'Basmati Premium Rice 1kg', 2.0, '110.00', '220.00'),
                    (?, ?, 'Fresh Farm Milk 1L', 3.0, '60.00', '180.00');
                """,
                (sale1_id, prod_map['Basmati Premium Rice 1kg'], sale1_id, prod_map['Fresh Farm Milk 1L']),
            )

            # Sale 2: Today, UPI, Atta (1 unit) + Rice (1 unit)
            # Atta: 1 * 220 = 220, Rice: 1 * 110 = 110. Subtotal: 330. Discount: 0. Total: 330.
            today_dt = datetime.now().strftime("%Y-%m-%d 15:45:00")
            cur.execute(
                """
                INSERT INTO sales (invoice_number, user_id, customer_name, customer_phone, subtotal, discount, tax, total_amount, payment_method, created_at)
                VALUES ('INV-TEST-0002', 1, 'Anita Sharma', '9123456780', '330.00', '0.00', '0.00', '330.00', 'upi', ?);
                """,
                (today_dt,),
            )
            sale2_id = cur.lastrowid
            cur.execute(
                """
                INSERT INTO sale_items (sale_id, product_id, product_name, quantity, unit_price, line_total)
                VALUES 
                    (?, ?, 'Organic Whole Wheat Atta 5kg', 1.0, '220.00', '220.00'),
                    (?, ?, 'Basmati Premium Rice 1kg', 1.0, '110.00', '110.00');
                """,
                (sale2_id, prod_map['Organic Whole Wheat Atta 5kg'], sale2_id, prod_map['Basmati Premium Rice 1kg']),
            )

            # Sale 3: Today, Card, Milk (2 L)
            # Milk: 2 * 60 = 120. Subtotal: 120. Discount: 0. Tax: 6.00. Total: 126.00.
            today_dt2 = datetime.now().strftime("%Y-%m-%d 19:30:00")
            cur.execute(
                """
                INSERT INTO sales (invoice_number, user_id, customer_name, customer_phone, subtotal, discount, tax, total_amount, payment_method, created_at)
                VALUES ('INV-TEST-0003', 1, 'Sunil Verma', '', '120.00', '0.00', '6.00', '126.00', 'card', ?);
                """,
                (today_dt2,),
            )
            sale3_id = cur.lastrowid
            cur.execute(
                """
                INSERT INTO sale_items (sale_id, product_id, product_name, quantity, unit_price, line_total)
                VALUES (?, ?, 'Fresh Farm Milk 1L', 2.0, '60.00', '120.00');
                """,
                (sale3_id, prod_map['Fresh Farm Milk 1L']),
            )

    def test_date_range_presets(self) -> None:
        """Verify date range presets generate proper ISO dates."""
        today = date.today().strftime("%Y-%m-%d")
        yesterday = (date.today() - timedelta(days=1)).strftime("%Y-%m-%d")

        s, e = SalesAnalyticsService.get_date_range_bounds("today")
        self.assertEqual(s, today)
        self.assertEqual(e, today)

        s, e = SalesAnalyticsService.get_date_range_bounds("yesterday")
        self.assertEqual(s, yesterday)
        self.assertEqual(e, yesterday)

        s, e = SalesAnalyticsService.get_date_range_bounds("last_7_days")
        self.assertEqual(e, today)
        self.assertEqual((date.today() - timedelta(days=6)).strftime("%Y-%m-%d"), s)

        s, e = SalesAnalyticsService.get_date_range_bounds("custom", "2026-01-01", "2026-01-31")
        self.assertEqual(s, "2026-01-01")
        self.assertEqual(e, "2026-01-31")

    def test_turnover_summary_aggregations(self) -> None:
        """Verify gross revenue, discount, orders, AOV, COGS and profit calculations."""
        # Query all test sales across past 7 days
        start, end = SalesAnalyticsService.get_date_range_bounds("last_7_days")
        summary = self.analytics_service.get_turnover_summary(start, end)

        self.assertEqual(summary.total_orders, 3)
        # Gross subtotal = 400 + 330 + 120 = 850.00
        self.assertEqual(summary.gross_subtotal, Decimal("850.00"))
        # Total discount = 20.00
        self.assertEqual(summary.total_discount, Decimal("20.00"))
        # Total tax = 6.00
        self.assertEqual(summary.total_tax, Decimal("6.00"))
        # Net revenue = 380 + 330 + 126 = 836.00
        self.assertEqual(summary.net_revenue, Decimal("836.00"))
        # Average order value = 836.00 / 3 = 278.67
        self.assertEqual(summary.average_order_value, Decimal("278.67"))
        # Total items sold: 2 (rice) + 3 (milk) + 1 (atta) + 1 (rice) + 2 (milk) = 9 units
        self.assertEqual(summary.total_items_sold, Decimal("9.00"))

        # COGS calculation:
        # Rice: 3 units * 80.00 = 240.00
        # Milk: 5 units * 45.00 = 225.00
        # Atta: 1 unit * 160.00 = 160.00
        # Total COGS = 240 + 225 + 160 = 625.00
        self.assertEqual(summary.total_cogs, Decimal("625.00"))
        # Gross profit = 836.00 - 625.00 = 211.00
        self.assertEqual(summary.gross_profit, Decimal("211.00"))
        # Margin % = (211.00 / 836.00) * 100 = 25.2%
        self.assertEqual(summary.gross_profit_margin_pct, Decimal("25.2"))

    def test_daily_sales_trend(self) -> None:
        """Verify time-series points and zero-filling on non-sale dates."""
        start, end = SalesAnalyticsService.get_date_range_bounds("last_7_days")
        trend = self.analytics_service.get_daily_sales_trend(start, end)

        # 7 continuous days
        self.assertEqual(len(trend), 7)

        # Yesterday and today must have orders > 0
        yesterday_str = (date.today() - timedelta(days=1)).strftime("%Y-%m-%d")
        today_str = date.today().strftime("%Y-%m-%d")

        yesterday_point = next(p for p in trend if p.date_str == yesterday_str)
        today_point = next(p for p in trend if p.date_str == today_str)

        self.assertEqual(yesterday_point.orders_count, 1)
        self.assertEqual(yesterday_point.revenue, Decimal("380.00"))

        self.assertEqual(today_point.orders_count, 2)
        self.assertEqual(today_point.revenue, Decimal("456.00"))

    def test_category_distribution(self) -> None:
        """Verify category sales breakdown and percentage contribution."""
        start, end = SalesAnalyticsService.get_date_range_bounds("last_7_days")
        cats = self.analytics_service.get_category_distribution(start, end)

        # Should have 2 categories: Grains, Rice & Flour and Dairy & Eggs
        self.assertTrue(len(cats) >= 2)

        grains = next((c for c in cats if "grain" in c.category_name.lower()), None)
        self.assertIsNotNone(grains)
        # Grains revenue: Rice (220 + 110 = 330) + Atta (220) = 550.00
        self.assertEqual(grains.total_revenue, Decimal("550.00"))

        dairy = next((c for c in cats if "dairy" in c.category_name.lower()), None)
        self.assertIsNotNone(dairy)
        # Dairy revenue: Milk (180 + 120 = 300.00)
        self.assertEqual(dairy.total_revenue, Decimal("300.00"))

        # Check share percentages: 550 / 850 = 64.7%, 300 / 850 = 35.3%
        self.assertEqual(grains.share_pct, Decimal("64.7"))
        self.assertEqual(dairy.share_pct, Decimal("35.3"))

    def test_top_selling_products(self) -> None:
        """Verify product ranking by revenue and volume."""
        start, end = SalesAnalyticsService.get_date_range_bounds("last_7_days")

        # Rank by revenue
        by_revenue = self.analytics_service.get_top_selling_products(start, end, sort_by="revenue")
        self.assertEqual(len(by_revenue), 3)

        # Top product by revenue is Rice (330.00), then Milk (300.00), then Atta (220.00)
        self.assertEqual(by_revenue[0].product_name, "Basmati Premium Rice 1kg")
        self.assertEqual(by_revenue[0].gross_revenue, Decimal("330.00"))
        self.assertEqual(by_revenue[0].cost_of_goods, Decimal("240.00"))
        self.assertEqual(by_revenue[0].gross_profit, Decimal("90.00"))

        # Rank by volume: Milk (5 units), Rice (3 units), Atta (1 unit)
        by_volume = self.analytics_service.get_top_selling_products(start, end, sort_by="volume")
        self.assertEqual(by_volume[0].product_name, "Fresh Farm Milk 1L")
        self.assertEqual(by_volume[0].quantity_sold, Decimal("5.00"))

    def test_hourly_distribution(self) -> None:
        """Verify 24 hours of traffic distribution."""
        start, end = SalesAnalyticsService.get_date_range_bounds("last_7_days")
        hourly = self.analytics_service.get_hourly_distribution(start, end)

        self.assertEqual(len(hourly), 24)
        # Hour 10 (10 AM) should have 1 order
        h10 = next(h for h in hourly if h.hour == 10)
        self.assertEqual(h10.orders_count, 1)
        self.assertEqual(h10.label, "10 AM")

        # Hour 15 (3 PM) should have 1 order
        h15 = next(h for h in hourly if h.hour == 15)
        self.assertEqual(h15.orders_count, 1)
        self.assertEqual(h15.label, "3 PM")

    def test_payment_method_breakdown(self) -> None:
        """Verify breakdown of payment tenders (cash, upi, card)."""
        start, end = SalesAnalyticsService.get_date_range_bounds("last_7_days")
        breakdowns = self.analytics_service.get_payment_method_breakdown(start, end)

        self.assertEqual(len(breakdowns), 3)
        methods = {b.payment_method: b for b in breakdowns}
        self.assertIn("CASH", methods)
        self.assertIn("UPI", methods)
        self.assertIn("CARD", methods)

        self.assertEqual(methods["CASH"].total_amount, Decimal("380.00"))
        self.assertEqual(methods["UPI"].total_amount, Decimal("330.00"))
        self.assertEqual(methods["CARD"].total_amount, Decimal("126.00"))

    def test_csv_ledger_export(self) -> None:
        """Verify export to CSV creates readable file with accurate headers and line items."""
        start, end = SalesAnalyticsService.get_date_range_bounds("last_7_days")
        out_csv = self.db_path.parent / "test_sales_export.csv"

        try:
            exported_path = self.analytics_service.export_sales_ledger_csv(start, end, out_csv)
            self.assertTrue(exported_path.exists())

            # Read back using pandas
            import pandas as pd
            df = pd.read_csv(exported_path)

            self.assertEqual(len(df), 5)  # 5 line items across 3 sales
            self.assertIn("Invoice Number", df.columns)
            self.assertIn("Customer Name", df.columns)
            self.assertIn("Product Name", df.columns)
            self.assertIn("Quantity", df.columns)
            self.assertIn("Line Total", df.columns)
            self.assertIn("Invoice Total Net", df.columns)
        finally:
            if out_csv.exists():
                out_csv.unlink()

    def test_pdf_report_export(self) -> None:
        """Verify executive PDF report compiles cleanly and generates a valid PDF."""
        start, end = SalesAnalyticsService.get_date_range_bounds("last_7_days")
        out_pdf = self.db_path.parent / "test_analytics_report.pdf"

        try:
            exported_path = self.analytics_service.export_summary_pdf(start, end, out_pdf)
            self.assertTrue(exported_path.exists())
            self.assertGreater(exported_path.stat().st_size, 1000)

            # Verify PDF starts with %PDF magic header
            with open(exported_path, "rb") as f:
                header = f.read(5)
                self.assertEqual(header, b"%PDF-")
        finally:
            if out_pdf.exists():
                out_pdf.unlink()


if __name__ == "__main__":
    unittest.main()
