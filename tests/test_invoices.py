"""Unit tests for Smart Grocery Invoice Generation & Sales History.

Verifies ReportLab PDF generation for 80mm thermal receipts and A4 tax invoices,
frozen line item retrieval, and sales history auditing.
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
from modules.billing_service import BillingService, Cart
from modules.product_service import ProductService
from reports.invoice_generator import InvoiceGenerator
from reports.sales_service import SalesHistoryService


class TestInvoiceGeneration(unittest.TestCase):
    """Test suite for PDF invoices and sales history ledger."""

    def setUp(self) -> None:
        """Create isolated test database and services."""
        self.temp_file = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.temp_file.close()
        self.db_path = Path(self.temp_file.name)
        self.db_manager = DatabaseManager(db_path=self.db_path)
        initialize_database(self.db_manager)

        self.prod_service = ProductService(self.db_manager)
        self.bill_service = BillingService(self.db_manager)
        self.sales_service = SalesHistoryService(self.db_manager)
        self.invoice_gen = InvoiceGenerator(self.db_manager)

        # Create test category & products
        cat_id = self.prod_service.get_categories()[0].category_id
        self.p1 = self.prod_service.create_product(
            name="Alphonso Mangoes 1kg",
            category_id=cat_id,
            purchase_price="120.00",
            selling_price="160.00",
            barcode="8901234777777",
            unit="kg",
            initial_stock="20.0",
        )
        self.p2 = self.prod_service.create_product(
            name="Pure Cow Ghee 500ml",
            category_id=cat_id,
            purchase_price="320.00",
            selling_price="390.00",
            barcode="8901234888888",
            unit="bottle",
            initial_stock="10.0",
        )

        # Complete a sample sale
        cart = Cart()
        cart.add_product(self.p1, quantity=Decimal("2.0"))  # 2 * 160 = 320
        cart.add_product(self.p2, quantity=Decimal("1.0"))  # 1 * 390 = 390
        # Subtotal: 710.00, discount: 10.00 -> 700.00
        cart.discount_type = "fixed"
        cart.discount_value = Decimal("10.00")

        self.completed_sale = self.bill_service.checkout(
            cart=cart,
            payment_method="upi",
            customer_name="Pooja Sharma",
            customer_phone="9876501234",
        )

    def tearDown(self) -> None:
        """Clean up database artifacts."""
        for ext in ["", "-wal", "-shm"]:
            f = Path(str(self.db_path) + ext)
            if f.exists():
                try:
                    f.unlink()
                except OSError:
                    pass

    # -------------------------------------------------------------------------
    # PDF Invoice Generation Tests
    # -------------------------------------------------------------------------

    def test_generate_thermal_receipt_pdf(self) -> None:
        """Verify ReportLab produces valid 80mm thermal receipt PDF file."""
        sale_data = {
            "invoice_number": self.completed_sale.invoice_number,
            "created_at": self.completed_sale.created_at,
            "customer_name": self.completed_sale.customer_name,
            "payment_method": self.completed_sale.payment_method,
            "subtotal": self.completed_sale.subtotal,
            "discount": self.completed_sale.discount,
            "tax": self.completed_sale.tax,
            "total_amount": self.completed_sale.total_amount,
            "items": self.completed_sale.items,
        }

        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as out_pdf:
            pdf_path = Path(out_pdf.name)

        try:
            result_path = self.invoice_gen.generate_thermal_receipt(sale_data, output_path=pdf_path)
            self.assertTrue(result_path.exists())
            self.assertGreater(result_path.stat().st_size, 500)

            # Verify standard PDF file header
            with open(result_path, "rb") as f:
                header = f.read(5)
                self.assertEqual(header, b"%PDF-")
        finally:
            if pdf_path.exists():
                pdf_path.unlink()

    def test_generate_a4_tax_invoice_pdf(self) -> None:
        """Verify ReportLab produces valid standard A4 formal invoice PDF."""
        sale_data = {
            "invoice_number": self.completed_sale.invoice_number,
            "created_at": self.completed_sale.created_at,
            "customer_name": self.completed_sale.customer_name,
            "customer_phone": self.completed_sale.customer_phone,
            "payment_method": self.completed_sale.payment_method,
            "subtotal": self.completed_sale.subtotal,
            "discount": self.completed_sale.discount,
            "tax": self.completed_sale.tax,
            "total_amount": self.completed_sale.total_amount,
            "items": self.completed_sale.items,
        }

        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as out_pdf:
            pdf_path = Path(out_pdf.name)

        try:
            result_path = self.invoice_gen.generate_a4_invoice(sale_data, output_path=pdf_path)
            self.assertTrue(result_path.exists())
            self.assertGreater(result_path.stat().st_size, 1000)

            with open(result_path, "rb") as f:
                header = f.read(5)
                self.assertEqual(header, b"%PDF-")
        finally:
            if pdf_path.exists():
                pdf_path.unlink()

    # -------------------------------------------------------------------------
    # Sales History Ledger Tests
    # -------------------------------------------------------------------------

    def test_sales_history_query(self) -> None:
        """Verify querying completed sales history list."""
        sales = self.sales_service.get_sales()
        self.assertEqual(len(sales), 1)

        sale_rec = sales[0]
        self.assertEqual(sale_rec.invoice_number, self.completed_sale.invoice_number)
        self.assertEqual(sale_rec.customer_name, "Pooja Sharma")
        self.assertEqual(sale_rec.total_amount, Decimal("700.00"))
        self.assertEqual(sale_rec.payment_method, "upi")
        self.assertEqual(sale_rec.items_count, 2)

    def test_sales_detail_and_frozen_items(self) -> None:
        """Verify fetching itemized details with immutable price snapshots."""
        detail = self.sales_service.get_sale_detail(self.completed_sale.invoice_number)
        self.assertIsNotNone(detail)
        self.assertEqual(len(detail.items), 2)

        item1 = detail.items[0]
        self.assertEqual(item1.product_name, "Alphonso Mangoes 1kg")
        self.assertEqual(item1.quantity, Decimal("2.0"))
        self.assertEqual(item1.unit_price, Decimal("160.00"))
        self.assertEqual(item1.line_total, Decimal("320.00"))


if __name__ == "__main__":
    unittest.main()
