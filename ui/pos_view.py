"""Point of Sale (POS) billing user interface for Smart Grocery.

Provides high-speed barcode checkout, interactive cart editing,
live discount and tax calculation, payment method recording,
and atomic transaction completion.
"""

from decimal import Decimal, InvalidOperation
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from modules.billing_service import BillingService, Cart, CartItem, CompletedSale
from modules.product_service import Product, ProductService, ValidationError
from reports.invoice_generator import InvoiceGenerator
from reports.printer_service import open_pdf_in_system_viewer


class CheckoutSuccessDialog(QDialog):
    """Modal dialog displayed upon successful checkout with invoice summary."""

    def __init__(
        self,
        sale: CompletedSale,
        invoice_generator: InvoiceGenerator | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.sale = sale
        self.generator = invoice_generator
        self.setWindowTitle("Sale Completed — Smart Grocery")
        self.setMinimumWidth(520)
        self.setModal(True)

        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(16)

        # Header Badge
        header_card = QFrame()
        header_card.setStyleSheet(
            "background-color: #ECFDF5; border: 1px solid #A7F3D0; border-radius: 8px; padding: 14px;"
        )
        h_layout = QVBoxLayout(header_card)
        h_layout.setSpacing(4)

        success_title = QLabel("✔  Sale Completed Successfully!")
        success_title.setStyleSheet("font-size: 18px; font-weight: 800; color: #065F46;")
        inv_label = QLabel(f"Invoice Number: {self.sale.invoice_number}")
        inv_label.setStyleSheet("font-size: 13px; font-weight: 700; color: #047857;")
        date_label = QLabel(f"Date & Time: {self.sale.created_at} • Payment: {self.sale.payment_method.upper()}")
        date_label.setStyleSheet("font-size: 11px; color: #065F46;")

        h_layout.addWidget(success_title)
        h_layout.addWidget(inv_label)
        h_layout.addWidget(date_label)
        layout.addWidget(header_card)

        # Customer Info
        cust_lbl = QLabel(f"Customer: {self.sale.customer_name}" + (f" ({self.sale.customer_phone})" if self.sale.customer_phone else ""))
        cust_lbl.setStyleSheet("font-size: 12px; color: #475569; font-weight: 500;")
        layout.addWidget(cust_lbl)

        # Itemized Summary Table
        table = QTableWidget()
        table.setColumnCount(4)
        table.setHorizontalHeaderLabels(["Item", "Qty", "Unit Price", "Total (₹)"])
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        table.setRowCount(len(self.sale.items))
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)

        for row, item in enumerate(self.sale.items):
            table.setItem(row, 0, QTableWidgetItem(item.name))

            qty_item = QTableWidgetItem(f"{item.quantity:g} {item.unit}")
            qty_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            table.setItem(row, 1, qty_item)

            price_item = QTableWidgetItem(f"₹ {item.unit_price:,.2f}")
            price_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            table.setItem(row, 2, price_item)

            tot_item = QTableWidgetItem(f"₹ {item.line_total:,.2f}")
            tot_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            table.setItem(row, 3, tot_item)

        layout.addWidget(table)

        # Financial Summary Card
        tot_card = QFrame()
        tot_card.setStyleSheet("background-color: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 6px; padding: 10px 14px;")
        tot_layout = QVBoxLayout(tot_card)
        tot_layout.setSpacing(4)

        sub_row = QHBoxLayout()
        sub_row.addWidget(QLabel("Subtotal:"))
        sub_val = QLabel(f"₹ {self.sale.subtotal:,.2f}")
        sub_val.setAlignment(Qt.AlignmentFlag.AlignRight)
        sub_row.addWidget(sub_val)
        tot_layout.addLayout(sub_row)

        if self.sale.discount > Decimal("0.00"):
            disc_row = QHBoxLayout()
            disc_row.addWidget(QLabel("Discount:"))
            disc_val = QLabel(f"- ₹ {self.sale.discount:,.2f}")
            disc_val.setStyleSheet("color: #059669; font-weight: 600;")
            disc_val.setAlignment(Qt.AlignmentFlag.AlignRight)
            disc_row.addWidget(disc_val)
            tot_layout.addLayout(disc_row)

        if self.sale.tax > Decimal("0.00"):
            tax_row = QHBoxLayout()
            tax_row.addWidget(QLabel("Tax:"))
            tax_val = QLabel(f"+ ₹ {self.sale.tax:,.2f}")
            tax_val.setAlignment(Qt.AlignmentFlag.AlignRight)
            tax_row.addWidget(tax_val)
            tot_layout.addLayout(tax_row)

        net_row = QHBoxLayout()
        net_lbl = QLabel("Total Paid:")
        net_lbl.setStyleSheet("font-size: 14px; font-weight: 700; color: #0F172A;")
        net_val = QLabel(f"₹ {self.sale.total_amount:,.2f}")
        net_val.setStyleSheet("font-size: 16px; font-weight: 800; color: #0D9488;")
        net_val.setAlignment(Qt.AlignmentFlag.AlignRight)
        net_row.addWidget(net_lbl)
        net_row.addWidget(net_val)
        tot_layout.addLayout(net_row)

        layout.addWidget(tot_card)

        # Dialog Buttons
        btn_row = QHBoxLayout()
        btn_row.addStretch()

        print_btn = QPushButton("🖨️  Print Receipt (Preview)")
        print_btn.setProperty("class", "secondary-btn")
        print_btn.clicked.connect(self._on_print_clicked)

        done_btn = QPushButton("Done / Next Sale (Enter)")
        done_btn.setProperty("class", "primary-btn")
        done_btn.clicked.connect(self.accept)

        btn_row.addWidget(print_btn)
        btn_row.addWidget(done_btn)
        layout.addLayout(btn_row)

    def _on_print_clicked(self) -> None:
        if self.generator:
            sale_dict = {
                "invoice_number": self.sale.invoice_number,
                "created_at": self.sale.created_at,
                "customer_name": self.sale.customer_name,
                "customer_phone": self.sale.customer_phone,
                "payment_method": self.sale.payment_method,
                "subtotal": self.sale.subtotal,
                "discount": self.sale.discount,
                "tax": self.sale.tax,
                "total_amount": self.sale.total_amount,
                "items": self.sale.items,
            }
            pdf_path = self.generator.generate_thermal_receipt(sale_dict)
            open_pdf_in_system_viewer(pdf_path)
        else:
            QMessageBox.information(
                self,
                "Invoice Receipt",
                f"Invoice #{self.sale.invoice_number} successfully stored in SQLite.",
            )


class PosView(QWidget):
    """Point of Sale checkout and billing view."""

    sale_completed = Signal(object)

    def __init__(
        self,
        billing_service: BillingService,
        product_service: ProductService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.billing_service = billing_service
        self.prod_service = product_service
        self.invoice_gen = InvoiceGenerator(billing_service.db_manager)
        self.cart = Cart()

        self._setup_ui()
        self.reload_catalog()

    @staticmethod
    def _create_key_hint(key: str, action: str) -> QWidget:
        container = QWidget()
        container.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        container.setFixedHeight(20)
        container.setStyleSheet("background: transparent; border: none; padding: 0; margin: 0;")
        layout = QHBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        key_lbl = QLabel(key)
        key_lbl.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        key_lbl.setFixedHeight(18)
        key_lbl.setStyleSheet(
            "background-color: #F1F5F9; color: #334155; border: 1px solid #CBD5E1; "
            "border-radius: 3px; padding: 0 4px; font-size: 10px; font-weight: 700; line-height: 1;"
        )

        action_lbl = QLabel(action)
        action_lbl.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        action_lbl.setStyleSheet("color: #64748B; font-size: 11px; font-weight: 500; margin: 0; padding: 0;")

        layout.addWidget(key_lbl)
        layout.addWidget(action_lbl)
        return container

    def _setup_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(16, 6, 16, 8)
        main_layout.setSpacing(6)

        # -------------------------------------------------------------
        # 1. Single-Line Compact Header Bar
        # Horizontal row: Title | Description | Stretch | Status | Shortcuts
        # -------------------------------------------------------------
        header_bar = QWidget()
        header_bar.setObjectName("POSHeaderBar")
        header_bar.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        header_bar.setFixedHeight(30)
        header_bar.setStyleSheet("background: transparent; border: none; padding: 0; margin: 0;")

        header_row = QHBoxLayout(header_bar)
        header_row.setContentsMargins(0, 0, 0, 0)
        header_row.setSpacing(8)
        header_row.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        # Left: Point of Sale (POS) Billing title
        title = QLabel("Point of Sale (POS) Billing")
        title.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        title.setStyleSheet("font-size: 15px; font-weight: 700; color: #0F172A; margin: 0; padding: 0;")
        header_row.addWidget(title)

        # Beside the title: Short description
        title_sep = QLabel("—")
        title_sep.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        title_sep.setStyleSheet("color: #94A3B8; font-size: 11px; margin: 0; padding: 0;")
        header_row.addWidget(title_sep)

        subtitle = QLabel("Billing")
        subtitle.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        subtitle.setStyleSheet("font-size: 11px; color: #64748B; margin: 0; padding: 0;")
        header_row.addWidget(subtitle)

        header_row.addStretch(1)

        # Right: USB Scanner Active (HID) status with a small green indicator
        self.scanner_status_pill = QLabel("🟢 USB Scanner Active (HID)")
        self.scanner_status_pill.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.scanner_status_pill.setStyleSheet(
            "color: #047857; font-size: 11px; font-weight: 600; background: transparent; border: none; padding: 0; margin: 0;"
        )
        header_row.addWidget(self.scanner_status_pill)

        # Subtle divider between scanner status and keyboard shortcuts
        divider = QLabel("│")
        divider.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        divider.setStyleSheet("color: #CBD5E1; font-size: 11px; background: transparent; border: none; padding: 0 2px;")
        header_row.addWidget(divider)

        # Right side: Keyboard shortcuts – F2 Focus Scanner, F4 Clear Cart, F12 Checkout
        header_row.addWidget(self._create_key_hint("F2", "Focus Scanner"))

        dot1 = QLabel("•")
        dot1.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        dot1.setStyleSheet("color: #CBD5E1; font-size: 10px; background: transparent; border: none; margin: 0 1px;")
        header_row.addWidget(dot1)

        header_row.addWidget(self._create_key_hint("F4", "Clear Cart"))

        dot2 = QLabel("•")
        dot2.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        dot2.setStyleSheet("color: #CBD5E1; font-size: 10px; background: transparent; border: none; margin: 0 1px;")
        header_row.addWidget(dot2)

        header_row.addWidget(self._create_key_hint("F12", "Checkout"))

        main_layout.addWidget(header_bar, 0)

        # Splitter: Left (Cart & Scan) vs Right (Billing Settlement)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        splitter.setChildrenCollapsible(False)

        # -------------------------------------------------------------
        # Left Panel: Product Input & Interactive Cart
        # -------------------------------------------------------------
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 6, 0)
        left_layout.setSpacing(6)

        # Barcode / Search Box Strip
        search_strip = QHBoxLayout()
        search_strip.setContentsMargins(0, 0, 0, 0)
        search_strip.setSpacing(8)

        self.barcode_input = QLineEdit()
        self.barcode_input.setObjectName("BarcodeSearchBox")
        self.barcode_input.setPlaceholderText("🔍  Search product name or scan barcode...")
        self.barcode_input.setFixedHeight(40)
        self.barcode_input.returnPressed.connect(self._on_barcode_entered)
        self.barcode_input.textChanged.connect(self._on_search_input_changed)
        search_strip.addWidget(self.barcode_input, stretch=3)

        self.qty_spin = QDoubleSpinBox()
        self.qty_spin.setRange(0.01, 9999.0)
        self.qty_spin.setDecimals(2)
        self.qty_spin.setValue(1.0)
        self.qty_spin.setPrefix("Qty: ")
        self.qty_spin.setFixedWidth(105)
        self.qty_spin.setFixedHeight(32)
        search_strip.addWidget(self.qty_spin)

        self.add_btn = QPushButton("➕  Add")
        self.add_btn.setProperty("class", "primary-btn")
        self.add_btn.setStyleSheet("padding: 4px 12px; min-height: 22px;")
        self.add_btn.setFixedHeight(32)
        self.add_btn.clicked.connect(self._on_barcode_entered)
        search_strip.addWidget(self.add_btn)

        left_layout.addLayout(search_strip)

        # Live Search Results Suggestion Box (Only searches Name & Barcode)
        self._cached_search_matches: list[Product] = []
        self.search_results_frame = QFrame()
        self.search_results_frame.setStyleSheet(
            "background-color: #FFFFFF; border: 1px solid #0D9488; border-radius: 6px; padding: 4px;"
        )
        self.search_results_frame.setVisible(False)
        s_res_layout = QVBoxLayout(self.search_results_frame)
        s_res_layout.setContentsMargins(6, 6, 6, 6)
        s_res_layout.setSpacing(4)

        s_hdr = QHBoxLayout()
        self.search_matches_lbl = QLabel("Matching Products (Name or Barcode):")
        self.search_matches_lbl.setStyleSheet("font-size: 11px; font-weight: 700; color: #0D9488;")
        s_hdr.addWidget(self.search_matches_lbl)
        s_hdr.addStretch()
        close_search_btn = QPushButton("✕")
        close_search_btn.setFixedSize(20, 20)
        close_search_btn.setStyleSheet("border: none; color: #64748B; font-weight: bold; font-size: 12px;")
        close_search_btn.clicked.connect(lambda: self.search_results_frame.setVisible(False))
        s_hdr.addWidget(close_search_btn)
        s_res_layout.addLayout(s_hdr)

        self.search_results_table = QTableWidget()
        self.search_results_table.setColumnCount(5)
        self.search_results_table.setHorizontalHeaderLabels([
            "Product Name",
            "Barcode",
            "Stock",
            "Price (₹)",
            "Action",
        ])
        s_header = self.search_results_table.horizontalHeader()
        s_header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        s_header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        s_header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        s_header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        s_header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.search_results_table.setColumnWidth(1, 110)
        s_header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.search_results_table.setColumnWidth(2, 70)
        s_header.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.search_results_table.setColumnWidth(3, 75)
        s_header.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self.search_results_table.setColumnWidth(4, 80)
        self.search_results_table.setColumnWidth(4, 70)
        self.search_results_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.search_results_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.search_results_table.setFixedHeight(130)
        self.search_results_table.doubleClicked.connect(self._on_search_result_double_clicked)
        s_res_layout.addWidget(self.search_results_table)

        left_layout.addWidget(self.search_results_frame)

        # Input error / warning banner (hidden when empty to preserve vertical space)
        self.scan_msg_label = QLabel("")
        self.scan_msg_label.setStyleSheet("color: #DC2626; font-size: 11px; font-weight: 600;")
        self.scan_msg_label.setWordWrap(True)
        self.scan_msg_label.setVisible(False)
        left_layout.addWidget(self.scan_msg_label)

        # Cart Table
        self.cart_table = QTableWidget()
        self.cart_table.setColumnCount(7)
        self.cart_table.setHorizontalHeaderLabels([
            "#",
            "Product Name",
            "Unit",
            "Price (₹)",
            "Quantity",
            "Total (₹)",
            "Remove",
        ])
        cart_header = self.cart_table.horizontalHeader()
        cart_header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.cart_table.setColumnWidth(0, 20)
        cart_header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        cart_header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.cart_table.setColumnWidth(2, 55)
        cart_header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.cart_table.setColumnWidth(3, 75)
        cart_header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.cart_table.setColumnWidth(4, 130)
        self.cart_table.setColumnWidth(4, 115)
        cart_header.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        self.cart_table.setColumnWidth(5, 85)
        cart_header.setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        self.cart_table.setColumnWidth(6, 45)
        self.cart_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.cart_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.cart_table.setAlternatingRowColors(True)
        left_layout.addWidget(self.cart_table)

        # Cart Bottom Summary Strip
        cart_bottom = QHBoxLayout()
        self.cart_summary_label = QLabel("Cart is currently empty.")
        self.cart_summary_label.setStyleSheet("color: #64748B; font-weight: 500; font-size: 12px;")
        cart_bottom.addWidget(self.cart_summary_label)
        cart_bottom.addStretch()

        self.clear_cart_btn = QPushButton("🗑️  Clear Cart (F4)")
        self.clear_cart_btn.setProperty("class", "danger-btn")
        self.clear_cart_btn.clicked.connect(self._on_clear_cart)
        cart_bottom.addWidget(self.clear_cart_btn)
        left_layout.addLayout(cart_bottom)

        splitter.addWidget(left_widget)

        # -------------------------------------------------------------
        # Right Panel: POS Order Summary & Settlement
        # Visual Hierarchy:
        # 1. Customer Details (At Top)
        # 2. Cart / Order Items Overview
        # 3. Subtotal
        # 4. Applicable Discount & Tax
        # 5. Final Payable Amount (Visually Prominent)
        # 6. Payment Options
        # 7. Complete Sale Button
        # -------------------------------------------------------------
        right_frame = QFrame()
        right_frame.setObjectName("POSRegisterFrame")
        right_layout = QVBoxLayout(right_frame)
        right_layout.setContentsMargins(10, 6, 10, 8)
        right_layout.setSpacing(6)

        reg_title = QLabel("Order Summary")
        reg_title.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        reg_title.setStyleSheet("font-size: 14px; font-weight: 700; color: #0F172A; margin: 0 0 2px 0; padding: 0;")
        right_layout.addWidget(reg_title)

        # 1. Customer Details (At Top)
        cust_box = QFrame()
        cust_box.setStyleSheet("background-color: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 6px; padding: 4px 8px;")
        cust_layout = QVBoxLayout(cust_box)
        cust_layout.setSpacing(4)
        cust_layout.setContentsMargins(4, 4, 4, 4)

        cust_hdr = QLabel("Customer Information")
        cust_hdr.setStyleSheet("font-size: 10px; font-weight: 700; color: #475569; text-transform: uppercase; letter-spacing: 0.5px;")
        cust_layout.addWidget(cust_hdr)

        c_name_row = QHBoxLayout()
        c_name_lbl = QLabel("Name:")
        c_name_lbl.setFixedWidth(55)
        c_name_lbl.setStyleSheet("color: #475569; font-size: 11px; font-weight: 500;")
        self.cust_name_input = QLineEdit()
        self.cust_name_input.setText("Walk-in Customer")
        self.cust_name_input.setPlaceholderText("Customer Name")
        c_name_row.addWidget(c_name_lbl)
        c_name_row.addWidget(self.cust_name_input)
        cust_layout.addLayout(c_name_row)

        c_phone_row = QHBoxLayout()
        c_phone_lbl = QLabel("Phone:")
        c_phone_lbl.setFixedWidth(55)
        c_phone_lbl.setStyleSheet("color: #475569; font-size: 11px; font-weight: 500;")
        self.cust_phone_input = QLineEdit()
        self.cust_phone_input.setPlaceholderText("Mobile / Phone number")
        c_phone_row.addWidget(c_phone_lbl)
        c_phone_row.addWidget(self.cust_phone_input)
        cust_layout.addLayout(c_phone_row)

        right_layout.addWidget(cust_box)

        # 2. Cart / Order Items Overview
        order_items_box = QFrame()
        order_items_box.setStyleSheet("background-color: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 6px; padding: 4px 8px;")
        order_items_layout = QVBoxLayout(order_items_box)
        order_items_layout.setSpacing(3)
        order_items_layout.setContentsMargins(4, 4, 4, 4)

        self.order_items_hdr = QLabel("Order Items (0)")
        self.order_items_hdr.setStyleSheet("font-size: 10px; font-weight: 700; color: #475569; text-transform: uppercase; letter-spacing: 0.5px;")
        self.order_items_detail = QLabel("Cart is currently empty.")
        self.order_items_detail.setStyleSheet("color: #64748B; font-size: 11px;")
        self.order_items_detail.setWordWrap(True)

        order_items_layout.addWidget(self.order_items_hdr)
        order_items_layout.addWidget(self.order_items_detail)
        right_layout.addWidget(order_items_box)

        # 3. Subtotal
        sub_layout = QHBoxLayout()
        sub_lbl = QLabel("Gross Subtotal:")
        sub_lbl.setStyleSheet("color: #475569; font-size: 13px; font-weight: 500;")
        self.subtotal_label = QLabel("₹ 0.00")
        self.subtotal_label.setStyleSheet("font-weight: 700; font-size: 14px; color: #0F172A;")
        self.subtotal_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        sub_layout.addWidget(sub_lbl)
        sub_layout.addWidget(self.subtotal_label)
        right_layout.addLayout(sub_layout)

        # 4. Applicable Discount and Tax
        disc_layout = QHBoxLayout()
        disc_lbl = QLabel("Discount:")
        disc_lbl.setStyleSheet("color: #475569; font-size: 12px; font-weight: 500;")
        disc_layout.addWidget(disc_lbl)
        self.discount_spin = QDoubleSpinBox()
        self.discount_spin.setRange(0.0, 99999.0)
        self.discount_spin.setDecimals(2)
        self.discount_spin.setValue(0.0)
        self.discount_spin.valueChanged.connect(self._on_discount_changed)
        disc_layout.addWidget(self.discount_spin)

        self.discount_type_combo = QComboBox()
        self.discount_type_combo.addItems(["₹ (Fixed)", "% (Percent)"])
        self.discount_type_combo.currentIndexChanged.connect(self._on_discount_changed)
        disc_layout.addWidget(self.discount_type_combo)
        right_layout.addLayout(disc_layout)

        tax_layout = QHBoxLayout()
        tax_lbl = QLabel("Applicable Tax (%):")
        tax_lbl.setStyleSheet("color: #475569; font-size: 12px; font-weight: 500;")
        tax_layout.addWidget(tax_lbl)
        self.tax_spin = QDoubleSpinBox()
        self.tax_spin.setRange(0.0, 100.0)
        self.tax_spin.setDecimals(2)
        self.tax_spin.setValue(0.0)
        self.tax_spin.valueChanged.connect(self._on_tax_changed)
        tax_layout.addWidget(self.tax_spin)
        right_layout.addLayout(tax_layout)

        # 5. Final Payable Amount (Visually Prominent at Bottom Portion)
        payable_banner = QFrame()
        payable_banner.setObjectName("PayableTotalBanner")
        pay_layout = QVBoxLayout(payable_banner)
        pay_layout.setContentsMargins(16, 12, 16, 12)
        pay_layout.setSpacing(2)

        net_hdr = QLabel("TOTAL PAYABLE AMOUNT")
        net_hdr.setStyleSheet("font-size: 10px; font-weight: 800; color: #94A3B8; letter-spacing: 0.5px;")
        self.total_payable_label = QLabel("₹ 0.00")
        self.total_payable_label.setObjectName("PayableTotalLabel")

        pay_layout.addWidget(net_hdr)
        pay_layout.addWidget(self.total_payable_label)
        right_layout.addWidget(payable_banner)

        # 6. Payment Options (Clear, distinct, visually distinguishable)
        pay_opt_lbl = QLabel("Payment Option")
        pay_opt_lbl.setStyleSheet("font-size: 11px; font-weight: 700; color: #475569; text-transform: uppercase; letter-spacing: 0.5px;")
        right_layout.addWidget(pay_opt_lbl)

        self.pay_button_group = QButtonGroup(self)
        self.pay_button_group.setExclusive(True)

        pay_grid = QGridLayout()
        pay_grid.setSpacing(8)

        methods = [
            ("💵  Cash", "cash", 0, 0),
            ("📱  UPI / QR", "upi", 0, 1),
            ("💳  Card", "card", 1, 0),
            ("🔀  Split", "split", 1, 1),
        ]

        self.payment_buttons: dict[str, QPushButton] = {}
        for label, code, r, c in methods:
            btn = QPushButton(label)
            btn.setProperty("class", "payment-btn")
            btn.setCheckable(True)
            btn.setFixedHeight(34)
            if code == "cash":
                btn.setChecked(True)
            btn.clicked.connect(self._on_payment_method_changed)
            self.pay_button_group.addButton(btn)
            btn.payment_code = code  # type: ignore
            self.payment_buttons[code] = btn
            pay_grid.addWidget(btn, r, c)

        right_layout.addLayout(pay_grid)

        # Cash Received & Change Due (Toggled when Cash is selected)
        self.cash_calc_frame = QFrame()
        self.cash_calc_frame.setStyleSheet(
            "background-color: #F8FAFC; border: 1px dashed #CBD5E1; border-radius: 6px; padding: 10px;"
        )
        cash_calc_layout = QVBoxLayout(self.cash_calc_frame)
        cash_calc_layout.setSpacing(6)

        cash_in_row = QHBoxLayout()
        cash_in_row.addWidget(QLabel("Cash Tendered (₹):"))
        self.cash_tendered_input = QLineEdit()
        self.cash_tendered_input.setPlaceholderText("0.00")
        self.cash_tendered_input.textChanged.connect(self._update_change_due)
        cash_in_row.addWidget(self.cash_tendered_input)
        cash_calc_layout.addLayout(cash_in_row)

        self.change_due_label = QLabel("Change Due: ₹ 0.00")
        self.change_due_label.setStyleSheet("font-weight: 700; color: #0D9488; font-size: 13px;")
        cash_calc_layout.addWidget(self.change_due_label)
        right_layout.addWidget(self.cash_calc_frame)

        # Checkout Error label
        self.checkout_error_label = QLabel("")
        self.checkout_error_label.setStyleSheet("color: #DC2626; font-size: 11px; font-weight: 600;")
        self.checkout_error_label.setWordWrap(True)
        right_layout.addWidget(self.checkout_error_label)

        # 7. Confirm / Complete Sale Button
        self.checkout_btn = QPushButton("⚡  Complete Sale (F12)")
        self.checkout_btn.setProperty("class", "checkout-btn")
        self.checkout_btn.setFixedHeight(40)
        self.checkout_btn.clicked.connect(self._on_checkout)
        right_layout.addWidget(self.checkout_btn)

        right_layout.addStretch()

        right_scroll = QScrollArea()
        right_scroll.setWidgetResizable(True)
        right_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        right_scroll.setFrameShape(QFrame.Shape.NoFrame)
        right_scroll.setContentsMargins(0, 0, 0, 0)
        right_scroll.setWidget(right_frame)

        splitter.addWidget(right_scroll)
        splitter.setSizes([670, 330])
        main_layout.addWidget(splitter, 1)

        # Focus barcode input on view initialization
        self.barcode_input.setFocus()

    def reload_catalog(self) -> None:
        """Cache or reload products catalog."""
        self._refresh_cart_display()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """Handle POS global function shortcuts."""
        if event.key() == Qt.Key.Key_F2:
            self.barcode_input.setFocus()
            self.barcode_input.selectAll()
            event.accept()
        elif event.key() == Qt.Key.Key_F4:
            self._on_clear_cart()
            event.accept()
        elif event.key() == Qt.Key.Key_F12:
            self._on_checkout()
            event.accept()
        else:
            super().keyPressEvent(event)

    def _on_search_input_changed(self, text: str) -> None:
        """Filter products strictly by name or barcode and display matching results."""
        clean_text = text.strip()
        if len(clean_text) < 1:
            self.search_results_frame.setVisible(False)
            return

        matches = self.prod_service.search_pos_products(clean_text, limit=10)
        if not matches:
            self.search_results_frame.setVisible(False)
            return

        self._populate_search_results(matches)
        self.search_results_frame.setVisible(True)

    def _populate_search_results(self, matches: list[Product]) -> None:
        """Populate the interactive matching products dropdown list."""
        self._cached_search_matches = matches
        self.search_results_table.setRowCount(len(matches))
        self.search_matches_lbl.setText(f"Matching Products ({len(matches)} found):")

        for row, prod in enumerate(matches):
            name_item = QTableWidgetItem(prod.name)
            bc_item = QTableWidgetItem(prod.barcode or "—")
            stock_item = QTableWidgetItem(f"{prod.stock_quantity:g} {prod.unit}")
            stock_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            price_item = QTableWidgetItem(f"₹ {prod.selling_price:,.2f}")
            price_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            add_btn = QPushButton("➕ Add")
            add_btn.setProperty("class", "table-btn")
            add_btn.setStyleSheet("background-color: #0D9488; color: #FFFFFF; font-weight: 600; padding: 2px 8px;")
            add_btn.clicked.connect(lambda _, p=prod: self._add_matched_product(p))

            self.search_results_table.setItem(row, 0, name_item)
            self.search_results_table.setItem(row, 1, bc_item)
            self.search_results_table.setItem(row, 2, stock_item)
            self.search_results_table.setItem(row, 3, price_item)
            self.search_results_table.setCellWidget(row, 4, add_btn)

    def _on_search_result_double_clicked(self) -> None:
        """Add double-clicked search match directly to cart."""
        row = self.search_results_table.currentRow()
        if 0 <= row < len(self._cached_search_matches):
            self._add_matched_product(self._cached_search_matches[row])

    def _set_scan_msg(self, text: str, color: str = "#DC2626") -> None:
        """Update scan status label and manage visibility to preserve vertical space."""
        clean = text.strip()
        self.scan_msg_label.setText(clean)
        self.scan_msg_label.setStyleSheet(f"color: {color}; font-size: 11px; font-weight: 600;")
        self.scan_msg_label.setVisible(bool(clean))

    def _add_matched_product(self, product: Product) -> None:
        """Add the selected matched product directly to cart and clear search."""
        qty = Decimal(str(self.qty_spin.value()))
        try:
            self.cart.add_product(product, quantity=qty)
            self.barcode_input.blockSignals(True)
            self.barcode_input.clear()
            self.barcode_input.blockSignals(False)
            self.qty_spin.setValue(1.0)
            self.search_results_frame.setVisible(False)
            self._set_scan_msg(f"✔ Added '{product.name}' ({qty:g} {product.unit}) to cart.", "#0D9488")
            self._refresh_cart_display()
        except ValidationError as e:
            self._set_scan_msg(f"⚠️ {e}", "#DC2626")
        finally:
            self.barcode_input.setFocus()

    def handle_scanned_barcode(self, barcode: str, quantity: Decimal | None = None) -> bool:
        """Handle incoming barcode from USB scanner or direct manual entry."""
        clean_code = barcode.strip()
        if not clean_code:
            return False

        qty = quantity if quantity is not None else Decimal(str(self.qty_spin.value()))
        self._set_scan_msg("")

        # 1. First attempt exact barcode match
        product = self.prod_service.get_product_by_barcode(clean_code)

        # 2. If not found by barcode, search strictly by name or barcode
        if not product:
            matches = self.prod_service.search_pos_products(clean_code, limit=10)
            if len(matches) == 1:
                product = matches[0]
            elif len(matches) > 1:
                exact = next((p for p in matches if p.name.lower() == clean_code.lower()), None)
                if exact:
                    product = exact
                else:
                    self._populate_search_results(matches)
                    self.search_results_frame.setVisible(True)
                    self._set_scan_msg(f"Found {len(matches)} matching products. Please choose one above.", "#0369A1")
                    return False

        if not product:
            self._set_scan_msg(f"❌ Product not found: '{clean_code}'. No matching name or barcode.", "#DC2626")
            self.barcode_input.selectAll()
            return False

        try:
            self.cart.add_product(product, quantity=qty)
            self.barcode_input.blockSignals(True)
            self.barcode_input.clear()
            self.barcode_input.blockSignals(False)
            self.qty_spin.setValue(1.0)
            self.search_results_frame.setVisible(False)
            self._set_scan_msg(f"✔ Added '{product.name}' ({qty:g} {product.unit}) to cart.", "#0D9488")
            self._refresh_cart_display()
            return True
        except ValidationError as e:
            self._set_scan_msg(f"⚠️ {e}", "#DC2626")
            return False
        finally:
            self.barcode_input.setFocus()

    def _on_barcode_entered(self) -> None:
        """Lookup product by barcode or name and add to cart."""
        code = self.barcode_input.text().strip()
        if code:
            self.handle_scanned_barcode(code)

    def _refresh_cart_display(self) -> None:
        """Re-render cart items, line totals, and payment calculations."""
        self.cart_table.setRowCount(len(self.cart.items))

        for row, item in enumerate(self.cart.items):
            # 0. Item #
            id_item = QTableWidgetItem(str(row + 1))
            id_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            # 1. Name
            name_item = QTableWidgetItem(item.name)

            # 2. Unit
            unit_item = QTableWidgetItem(item.unit)
            unit_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            # 3. Price
            price_item = QTableWidgetItem(f"{item.unit_price:,.2f}")
            price_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            # 4. Quantity widget (+ / - buttons and value)
            qty_widget = QWidget()
            qty_layout = QHBoxLayout(qty_widget)
            qty_layout.setContentsMargins(2, 2, 2, 2)
            qty_layout.setSpacing(4)

            minus_btn = QPushButton("−")
            minus_btn.setProperty("class", "table-btn")
            minus_btn.setFixedSize(24, 24)
            minus_btn.clicked.connect(lambda _, pid=item.product_id: self._adjust_item_qty(pid, delta=Decimal("-1.0")))

            qty_lbl = QLabel(f"{item.quantity:g}")
            qty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            qty_lbl.setStyleSheet("font-weight: 700; color: #0F172A;")

            plus_btn = QPushButton("+")
            plus_btn.setProperty("class", "table-btn")
            plus_btn.setFixedSize(24, 24)
            plus_btn.clicked.connect(lambda _, pid=item.product_id: self._adjust_item_qty(pid, delta=Decimal("1.0")))

            qty_layout.addWidget(minus_btn)
            qty_layout.addWidget(qty_lbl)
            qty_layout.addWidget(plus_btn)

            # 5. Line Total
            tot_item = QTableWidgetItem(f"{item.line_total:,.2f}")
            tot_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            # 6. Remove Button
            del_widget = QWidget()
            del_layout = QHBoxLayout(del_widget)
            del_layout.setContentsMargins(2, 2, 2, 2)
            del_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
            del_btn = QPushButton("✕")
            del_btn.setProperty("class", "danger-btn")
            del_btn.setFixedSize(26, 24)
            del_btn.clicked.connect(lambda _, pid=item.product_id: self._remove_item(pid))
            del_layout.addWidget(del_btn)

            self.cart_table.setItem(row, 0, id_item)
            self.cart_table.setItem(row, 1, name_item)
            self.cart_table.setItem(row, 2, unit_item)
            self.cart_table.setItem(row, 3, price_item)
            self.cart_table.setCellWidget(row, 4, qty_widget)
            self.cart_table.setItem(row, 5, tot_item)
            self.cart_table.setCellWidget(row, 6, del_widget)

        # Update summary labels
        if self.cart.is_empty:
            self.cart_summary_label.setText("Cart is currently empty.")
            self.order_items_hdr.setText("Order Items (0)")
            self.order_items_detail.setText("Cart is currently empty.")
        else:
            self.cart_summary_label.setText(
                f"Cart: {len(self.cart.items)} unique items • {self.cart.total_units:g} total units"
            )
            self.order_items_hdr.setText(f"Order Items ({len(self.cart.items)})")
            items_preview = ", ".join(f"{it.name} (x{it.quantity:g})" for it in self.cart.items[:3])
            if len(self.cart.items) > 3:
                items_preview += f" + {len(self.cart.items) - 3} more"
            self.order_items_detail.setText(f"{items_preview} • Total Units: {self.cart.total_units:g}")

        self.subtotal_label.setText(f"₹ {self.cart.subtotal:,.2f}")
        self.total_payable_label.setText(f"₹ {self.cart.total_amount:,.2f}")
        self._update_change_due()

    def _adjust_item_qty(self, product_id: int, delta: Decimal) -> None:
        item = self.cart.find_item(product_id)
        if not item:
            return

        new_qty = item.quantity + delta
        try:
            self.cart.update_quantity(product_id, new_qty)
            self._set_scan_msg("")
        except ValidationError as e:
            self._set_scan_msg(f"⚠️ {e}")
        self._refresh_cart_display()

    def _remove_item(self, product_id: int) -> None:
        self.cart.remove_item(product_id)
        self._refresh_cart_display()

    def _on_clear_cart(self) -> None:
        if self.cart.is_empty:
            return
        confirm = QMessageBox.question(
            self,
            "Clear Current Cart",
            "Are you sure you want to empty the current cart?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if confirm == QMessageBox.StandardButton.Yes:
            self.cart.clear()
            self._refresh_cart_display()
            self.barcode_input.setFocus()

    def _on_discount_changed(self) -> None:
        val = Decimal(str(self.discount_spin.value()))
        dtype = "percent" if self.discount_type_combo.currentIndex() == 1 else "fixed"
        self.cart.discount_type = dtype
        self.cart.discount_value = val
        self._refresh_cart_display()

    def _on_tax_changed(self) -> None:
        rate = Decimal(str(self.tax_spin.value()))
        self.cart.tax_rate_percent = rate
        self._refresh_cart_display()

    def _get_selected_payment_method(self) -> str:
        for btn in self.pay_button_group.buttons():
            if btn.isChecked():
                return getattr(btn, "payment_code", "cash")
        return "cash"

    def _on_payment_method_changed(self) -> None:
        method = self._get_selected_payment_method()
        self.cash_calc_frame.setVisible(method == "cash")
        self._update_change_due()

    def _update_change_due(self) -> None:
        if not self.cash_calc_frame.isVisible():
            return

        tendered_str = self.cash_tendered_input.text().strip()
        if not tendered_str:
            self.change_due_label.setText("Change Due: ₹ 0.00")
            return

        try:
            tendered = Decimal(tendered_str)
            change = tendered - self.cart.total_amount
            if change >= Decimal("0.00"):
                self.change_due_label.setText(f"Change Due: ₹ {change:,.2f}")
                self.change_due_label.setStyleSheet("font-weight: 700; color: #0D9488; font-size: 13px;")
            else:
                short = abs(change)
                self.change_due_label.setText(f"Short Amount: - ₹ {short:,.2f}")
                self.change_due_label.setStyleSheet("font-weight: 700; color: #DC2626; font-size: 13px;")
        except (InvalidOperation, ValueError):
            self.change_due_label.setText("Invalid tendered amount")

    def _on_checkout(self) -> None:
        """Commit cart checkout and show completion invoice modal."""
        self.checkout_error_label.setText("")

        if self.cart.is_empty:
            self.checkout_error_label.setText("Cart is empty. Please scan or add items before checkout.")
            self.barcode_input.setFocus()
            return

        method = self._get_selected_payment_method()
        cust_name = self.cust_name_input.text().strip()
        cust_phone = self.cust_phone_input.text().strip()

        # Validate cash tendered
        if method == "cash":
            tendered_str = self.cash_tendered_input.text().strip()
            if tendered_str:
                try:
                    tendered = Decimal(tendered_str)
                    if tendered < self.cart.total_amount:
                        self.checkout_error_label.setText(
                            f"Cash tendered (₹ {tendered:,.2f}) is less than payable amount (₹ {self.cart.total_amount:,.2f})."
                        )
                        return
                except (InvalidOperation, ValueError):
                    self.checkout_error_label.setText("Please enter a valid numeric cash amount.")
                    return

        try:
            completed_sale = self.billing_service.checkout(
                cart=self.cart,
                payment_method=method,
                customer_name=cust_name,
                customer_phone=cust_phone,
            )

            # Reset cart state
            self.cart.clear()
            self.cash_tendered_input.clear()
            self.cust_name_input.setText("Walk-in Customer")
            self.cust_phone_input.clear()
            self._refresh_cart_display()

            # Emit notification signal to refresh other views and dashboard
            self.sale_completed.emit(completed_sale)

            # Display modal receipt confirmation
            dlg = CheckoutSuccessDialog(completed_sale, invoice_generator=self.invoice_gen, parent=self)
            dlg.exec()

        except ValidationError as e:
            self.checkout_error_label.setText(str(e))
        finally:
            self.barcode_input.setFocus()
