"""Sales ledger and invoice printing user interface for Smart Grocery.

Provides historical transaction search, itemized snapshot inspection,
and dual-format PDF generation (80mm thermal receipt & standard A4).
"""

from decimal import Decimal
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from database.connection import DatabaseManager
from reports.invoice_generator import InvoiceGenerator
from reports.printer_service import open_pdf_in_system_viewer, prompt_print_dialog
from reports.sales_service import SaleDetail, SaleRecord, SalesHistoryService


class InvoicePreviewDialog(QDialog):
    """Modal dialog displaying itemized invoice snapshot and PDF printing controls."""

    def __init__(
        self,
        invoice_number: str,
        sales_service: SalesHistoryService,
        invoice_generator: InvoiceGenerator,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.invoice_num = invoice_number
        self.sales_service = sales_service
        self.generator = invoice_generator
        self.sale_detail = self.sales_service.get_sale_detail(invoice_number)

        self.setWindowTitle(f"Invoice Details — {invoice_number}")
        self.resize(720, 560)
        self.setModal(True)

        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(16)

        if not self.sale_detail:
            layout.addWidget(QLabel(f"Error: Invoice '{self.invoice_num}' not found."))
            return

        rec = self.sale_detail.record

        # Header Info Card
        hdr_card = QFrame()
        hdr_card.setStyleSheet("background-color: #F8FAFC; border: 1px solid #CBD5E1; border-radius: 8px; padding: 14px;")
        hdr_layout = QVBoxLayout(hdr_card)
        hdr_layout.setSpacing(4)

        top_row = QHBoxLayout()
        title = QLabel(f"TAX INVOICE: {rec.invoice_number}")
        title.setStyleSheet("font-size: 17px; font-weight: 800; color: #0F172A;")
        badge = QLabel(f"PAYMENT: {rec.payment_method.upper()}")
        badge.setStyleSheet(
            "background-color: #ECFDF5; color: #065F46; border: 1px solid #A7F3D0; border-radius: 4px; padding: 2px 8px; font-weight: 700; font-size: 10px;"
        )
        top_row.addWidget(title)
        top_row.addStretch()
        top_row.addWidget(badge)
        hdr_layout.addLayout(top_row)

        sub_row = QHBoxLayout()
        date_lbl = QLabel(f"Date & Time: {rec.created_at}")
        date_lbl.setStyleSheet("font-size: 11px; color: #64748B;")
        cust_lbl = QLabel(f"Customer: {rec.customer_name}" + (f" ({rec.customer_phone})" if rec.customer_phone else ""))
        cust_lbl.setStyleSheet("font-size: 11px; color: #475569; font-weight: 600;")
        sub_row.addWidget(date_lbl)
        sub_row.addStretch()
        sub_row.addWidget(cust_lbl)
        hdr_layout.addLayout(sub_row)

        layout.addWidget(hdr_card)

        # Frozen Line Items Table
        table = QTableWidget()
        table.setColumnCount(5)
        table.setHorizontalHeaderLabels(["#", "Product Snapshot", "Quantity", "Sold Unit Price", "Line Total (₹)"])
        table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        table.setRowCount(len(self.sale_detail.items))
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.setAlternatingRowColors(True)

        for row, item in enumerate(self.sale_detail.items):
            id_item = QTableWidgetItem(str(row + 1))
            id_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            name_item = QTableWidgetItem(item.product_name)

            qty_item = QTableWidgetItem(f"{item.quantity:g}")
            qty_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            price_item = QTableWidgetItem(f"₹ {item.unit_price:,.2f}")
            price_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            total_item = QTableWidgetItem(f"₹ {item.line_total:,.2f}")
            total_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            table.setItem(row, 0, id_item)
            table.setItem(row, 1, name_item)
            table.setItem(row, 2, qty_item)
            table.setItem(row, 3, price_item)
            table.setItem(row, 4, total_item)

        layout.addWidget(table)

        # Financial Breakdown Strip
        tot_card = QFrame()
        tot_card.setStyleSheet("background-color: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 6px; padding: 10px 14px;")
        tot_layout = QHBoxLayout(tot_card)

        tot_layout.addWidget(QLabel(f"Subtotal: <b>₹ {rec.subtotal:,.2f}</b>"))
        tot_layout.addSpacing(20)
        tot_layout.addWidget(QLabel(f"Discount: <b>- ₹ {rec.discount:,.2f}</b>"))
        tot_layout.addSpacing(20)
        tot_layout.addWidget(QLabel(f"Tax: <b>+ ₹ {rec.tax:,.2f}</b>"))
        tot_layout.addStretch()

        net_lbl = QLabel(f"Total Amount: ₹ {rec.total_amount:,.2f}")
        net_lbl.setStyleSheet("font-size: 15px; font-weight: 800; color: #0D9488;")
        tot_layout.addWidget(net_lbl)
        layout.addWidget(tot_card)

        # Action Buttons
        btn_row = QHBoxLayout()

        thermal_btn = QPushButton("🧾  Print 80mm Thermal Receipt")
        thermal_btn.setProperty("class", "primary-btn")
        thermal_btn.clicked.connect(self._print_thermal)

        a4_btn = QPushButton("📄  Generate Formal A4 PDF")
        a4_btn.setProperty("class", "secondary-btn")
        a4_btn.clicked.connect(self._print_a4)

        close_btn = QPushButton("Close")
        close_btn.setProperty("class", "secondary-btn")
        close_btn.clicked.connect(self.accept)

        btn_row.addWidget(thermal_btn)
        btn_row.addWidget(a4_btn)
        btn_row.addStretch()
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

    def _prepare_sale_dict(self) -> dict[str, Any]:
        rec = self.sale_detail.record  # type: ignore
        return {
            "invoice_number": rec.invoice_number,
            "created_at": rec.created_at,
            "customer_name": rec.customer_name,
            "customer_phone": rec.customer_phone,
            "payment_method": rec.payment_method,
            "subtotal": rec.subtotal,
            "discount": rec.discount,
            "tax": rec.tax,
            "total_amount": rec.total_amount,
            "items": [
                {
                    "product_name": item.product_name,
                    "quantity": item.quantity,
                    "unit_price": item.unit_price,
                    "line_total": item.line_total,
                }
                for item in self.sale_detail.items  # type: ignore
            ],
        }

    def _print_thermal(self) -> None:
        data = self._prepare_sale_dict()
        pdf_path = self.generator.generate_thermal_receipt(data)
        open_pdf_in_system_viewer(pdf_path)

    def _print_a4(self) -> None:
        data = self._prepare_sale_dict()
        pdf_path = self.generator.generate_a4_invoice(data)
        open_pdf_in_system_viewer(pdf_path)


class SalesView(QWidget):
    """Main view for sales ledger inspection, filtering, and invoice reprinting."""

    def __init__(
        self,
        db_manager: DatabaseManager,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.db_manager = db_manager
        self.sales_service = SalesHistoryService(db_manager)
        self.invoice_gen = InvoiceGenerator(db_manager)

        self._setup_ui()
        self.refresh_sales()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(14)

        # Header Strip
        header_row = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(4)

        title = QLabel("Sales History & Invoicing")
        title.setObjectName("HeaderTitle")
        subtitle = QLabel("Browse historical invoices, audit price snapshots, and reprint customer receipts.")
        subtitle.setObjectName("HeaderSubtitle")
        title_col.addWidget(title)
        title_col.addWidget(subtitle)
        header_row.addLayout(title_col)
        header_row.addStretch()

        self.refresh_btn = QPushButton("🔄  Refresh")
        self.refresh_btn.setProperty("class", "secondary-btn")
        self.refresh_btn.clicked.connect(self.refresh_sales)
        header_row.addWidget(self.refresh_btn)
        layout.addLayout(header_row)

        # Filter Strip Card
        filter_card = QFrame()
        filter_card.setProperty("class", "section-card")
        filter_card.setStyleSheet("padding: 12px 16px; border-radius: 8px;")
        f_layout = QHBoxLayout(filter_card)
        f_layout.setContentsMargins(0, 0, 0, 0)
        f_layout.setSpacing(12)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("🔍  Search by Invoice #, Customer Name, or Phone...")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self._apply_filter)
        f_layout.addWidget(self.search_input, stretch=3)

        self.payment_filter = QComboBox()
        self.payment_filter.addItems(["All Payment Methods", "Cash", "UPI", "Card", "Split"])
        self.payment_filter.currentIndexChanged.connect(self._apply_filter)
        f_layout.addWidget(self.payment_filter, stretch=1)

        layout.addWidget(filter_card)

        # Count & Turnover Summary Strip
        summary_row = QHBoxLayout()
        self.summary_label = QLabel("Showing 0 sales")
        self.summary_label.setStyleSheet("color: #64748B; font-size: 12px; font-weight: 500;")
        summary_row.addWidget(self.summary_label)
        summary_row.addStretch()
        layout.addLayout(summary_row)

        # Sales Ledger Table
        self.table = QTableWidget()
        self.table.setColumnCount(9)
        self.table.setHorizontalHeaderLabels([
            "Invoice #",
            "Date & Time",
            "Customer Name",
            "Items",
            "Payment",
            "Subtotal (₹)",
            "Discount (₹)",
            "Total Amount (₹)",
            "Actions",
        ])
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(0, 125)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(1, 135)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(3, 55)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(4, 75)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(5, 85)
        header.setSectionResizeMode(6, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(6, 80)
        header.setSectionResizeMode(7, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(7, 95)
        header.setSectionResizeMode(8, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(8, 110)

        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.doubleClicked.connect(self._on_row_double_clicked)
        layout.addWidget(self.table)

    def refresh_sales(self) -> None:
        """Fetch latest sales ledger from database."""
        self._apply_filter()

    def _apply_filter(self) -> None:
        search = self.search_input.text().strip()
        pay_idx = self.payment_filter.currentIndex()
        pay_map = {0: "all", 1: "cash", 2: "upi", 3: "card", 4: "split"}
        pay_method = pay_map.get(pay_idx, "all")

        sales = self.sales_service.get_sales(search_term=search, payment_method=pay_method)
        total_turnover = sum((s.total_amount for s in sales), Decimal("0.00"))

        self.summary_label.setText(
            f"Showing {len(sales)} completed transactions • Total Turnover: ₹ {total_turnover:,.2f}"
        )
        self._populate_table(sales)

    def _populate_table(self, sales: list[SaleRecord]) -> None:
        self.table.setRowCount(len(sales))

        for row, sale in enumerate(sales):
            inv_item = QTableWidgetItem(sale.invoice_number)
            inv_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            time_item = QTableWidgetItem(sale.created_at)

            cust_text = sale.customer_name + (f" ({sale.customer_phone})" if sale.customer_phone else "")
            cust_item = QTableWidgetItem(cust_text)
            cust_item.setToolTip(cust_text)

            items_item = QTableWidgetItem(str(sale.items_count))
            items_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            pay_item = QTableWidgetItem(sale.payment_method.upper())
            pay_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            sub_item = QTableWidgetItem(f"{sale.subtotal:,.2f}")
            sub_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            disc_item = QTableWidgetItem(f"{sale.discount:,.2f}")
            disc_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            tot_item = QTableWidgetItem(f"{sale.total_amount:,.2f}")
            tot_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            tot_item.setForeground(Qt.GlobalColor.darkGreen)

            self.table.setItem(row, 0, inv_item)
            self.table.setItem(row, 1, time_item)
            self.table.setItem(row, 2, cust_item)
            self.table.setItem(row, 3, items_item)
            self.table.setItem(row, 4, pay_item)
            self.table.setItem(row, 5, sub_item)
            self.table.setItem(row, 6, disc_item)
            self.table.setItem(row, 7, tot_item)

            # View action button
            view_btn = QPushButton("View Invoice")
            view_btn.setProperty("class", "table-btn")
            view_btn.clicked.connect(lambda _, inv=sale.invoice_number: self._open_invoice_dialog(inv))
            self.table.setCellWidget(row, 8, view_btn)

    def _open_invoice_dialog(self, invoice_number: str) -> None:
        dlg = InvoicePreviewDialog(
            invoice_number=invoice_number,
            sales_service=self.sales_service,
            invoice_generator=self.invoice_gen,
            parent=self,
        )
        dlg.exec()

    def _on_row_double_clicked(self) -> None:
        row = self.table.currentRow()
        inv_item = self.table.item(row, 0)
        if inv_item:
            self._open_invoice_dialog(inv_item.text())
