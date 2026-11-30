"""Inventory and stock auditing user interface for Smart Grocery.

Provides stock level monitoring, low-stock threshold alerts, supplier stock-in receipts,
physical inventory count adjustments, and an auditable movement journal.
"""

from decimal import Decimal
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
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
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from modules.inventory_service import InventoryItem, InventoryService, StockMovement
from modules.product_service import Product, ProductService, ValidationError


class ReceiveStockDialog(QDialog):
    """Modal dialog for recording incoming supplier stock."""

    def __init__(
        self,
        inventory_service: InventoryService,
        product_service: ProductService,
        preselected_product_id: int | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.inv_service = inventory_service
        self.prod_service = product_service
        self.preselected_id = preselected_product_id

        self.setWindowTitle("Receive Stock (Supplier Stock In) — Smart Grocery")
        self.setMinimumWidth(500)
        self.setModal(True)

        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(16)

        # Header
        header = QLabel("Record Stock Inward")
        header.setStyleSheet("font-size: 18px; font-weight: 700; color: #0F172A;")
        sub = QLabel("Add received supplier goods into inventory. Creates an auditable stock movement record.")
        sub.setStyleSheet("font-size: 12px; color: #64748B;")
        layout.addWidget(header)
        layout.addWidget(sub)

        # Form Layout
        grid = QGridLayout()
        grid.setSpacing(12)

        # Product Selector
        grid.addWidget(QLabel("Select Product *"), 0, 0)
        self.product_combo = QComboBox()
        self.products = self.prod_service.get_products(active_only=True)
        for p in self.products:
            self.product_combo.addItem(f"{p.name} ({p.unit})", p.product_id)
        if self.preselected_id:
            idx = self.product_combo.findData(self.preselected_id)
            if idx >= 0:
                self.product_combo.setCurrentIndex(idx)
        self.product_combo.currentIndexChanged.connect(self._on_product_changed)
        grid.addWidget(self.product_combo, 0, 1)

        # Current Stock Display
        grid.addWidget(QLabel("Current Stock"), 1, 0)
        self.current_stock_label = QLabel("0.0")
        self.current_stock_label.setStyleSheet("font-weight: 700; color: #0F172A;")
        grid.addWidget(self.current_stock_label, 1, 1)

        # Quantity to Receive
        grid.addWidget(QLabel("Quantity to Receive *"), 2, 0)
        self.quantity_spin = QDoubleSpinBox()
        self.quantity_spin.setRange(0.01, 999999.0)
        self.quantity_spin.setDecimals(2)
        self.quantity_spin.setValue(10.0)
        self.quantity_spin.valueChanged.connect(self._update_preview)
        grid.addWidget(self.quantity_spin, 2, 1)

        # Supplier / PO Reference
        grid.addWidget(QLabel("PO / Invoice Ref"), 3, 0)
        self.reference_input = QLineEdit()
        self.reference_input.setPlaceholderText("e.g. PO-2026-0045 or Supplier Bill #")
        grid.addWidget(self.reference_input, 3, 1)

        # Reason / Notes
        grid.addWidget(QLabel("Receipt Reason"), 4, 0)
        self.reason_input = QLineEdit()
        self.reason_input.setText("Supplier Stock Delivery")
        grid.addWidget(self.reason_input, 4, 1)

        # Resulting Stock Preview
        self.preview_label = QLabel("Resulting Stock: —")
        self.preview_label.setStyleSheet("font-weight: 600; color: #0D9488; font-size: 13px;")
        grid.addWidget(self.preview_label, 5, 0, 1, 2)

        layout.addLayout(grid)

        # Error notification
        self.error_label = QLabel("")
        self.error_label.setStyleSheet("color: #DC2626; font-size: 12px; font-weight: 500;")
        self.error_label.setWordWrap(True)
        layout.addWidget(self.error_label)

        # Dialog Buttons
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setProperty("class", "secondary-btn")
        self.cancel_btn.clicked.connect(self.reject)

        self.save_btn = QPushButton("Commit Stock In")
        self.save_btn.setProperty("class", "primary-btn")
        self.save_btn.clicked.connect(self._on_save)

        btn_layout.addWidget(self.cancel_btn)
        btn_layout.addWidget(self.save_btn)
        layout.addLayout(btn_layout)

        self._on_product_changed()

    def _get_current_product(self) -> Product | None:
        prod_id = self.product_combo.currentData()
        if prod_id is None:
            return None
        return next((p for p in self.products if p.product_id == prod_id), None)

    def _on_product_changed(self) -> None:
        prod = self._get_current_product()
        if prod:
            self.current_stock_label.setText(f"{prod.stock_quantity:g} {prod.unit}")
        else:
            self.current_stock_label.setText("—")
        self._update_preview()

    def _update_preview(self) -> None:
        prod = self._get_current_product()
        if not prod:
            self.preview_label.setText("Resulting Stock: —")
            return

        add_qty = Decimal(str(self.quantity_spin.value()))
        new_qty = prod.stock_quantity + add_qty
        self.preview_label.setText(f"Resulting Stock: {new_qty:g} {prod.unit} (+{add_qty:g})")

    def _on_save(self) -> None:
        prod = self._get_current_product()
        if not prod:
            self.error_label.setText("Please select a valid product.")
            return

        qty = self.quantity_spin.value()
        ref = self.reference_input.text().strip()
        reason = self.reason_input.text().strip()

        try:
            self.inv_service.receive_stock(
                product_id=prod.product_id,
                quantity=qty,
                reference_id=ref,
                reason=reason,
            )
            self.accept()
        except ValidationError as e:
            self.error_label.setText(str(e))


class AdjustStockDialog(QDialog):
    """Modal dialog for reconciling physical inventory counts with auditable deltas."""

    def __init__(
        self,
        inventory_service: InventoryService,
        product: InventoryItem | Product,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.inv_service = inventory_service
        self.product = product

        self.setWindowTitle(f"Reconcile Stock — {product.name}")
        self.setMinimumWidth(500)
        self.setModal(True)

        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(16)

        # Header
        header = QLabel("Physical Stock Adjustment")
        header.setStyleSheet("font-size: 18px; font-weight: 700; color: #0F172A;")
        sub = QLabel(f"Reconcile recorded inventory for '{self.product.name}' to match physical count.")
        sub.setStyleSheet("font-size: 12px; color: #64748B;")
        layout.addWidget(header)
        layout.addWidget(sub)

        # Form Layout
        grid = QGridLayout()
        grid.setSpacing(12)

        # Current Recorded Stock
        grid.addWidget(QLabel("Recorded Stock"), 0, 0)
        curr_lbl = QLabel(f"{self.product.stock_quantity:g} {self.product.unit}")
        curr_lbl.setStyleSheet("font-weight: 700; font-size: 14px; color: #0F172A;")
        grid.addWidget(curr_lbl, 0, 1)

        # New Actual Physical Count
        grid.addWidget(QLabel("Actual Physical Count *"), 1, 0)
        self.new_count_spin = QDoubleSpinBox()
        self.new_count_spin.setRange(0.0, 999999.0)
        self.new_count_spin.setDecimals(2)
        self.new_count_spin.setValue(float(self.product.stock_quantity))
        self.new_count_spin.valueChanged.connect(self._update_delta_preview)
        grid.addWidget(self.new_count_spin, 1, 1)

        # Adjustment Reason
        grid.addWidget(QLabel("Reason Code *"), 2, 0)
        self.reason_combo = QComboBox()
        self.reason_combo.addItems([
            "Physical Audit Discrepancy",
            "Damaged / Expired Packaging",
            "Wastage / Spillage",
            "Unrecorded Theft / Shrinkage",
            "Customer Return / Restock",
            "Correction / Other",
        ])
        grid.addWidget(self.reason_combo, 2, 1)

        # Additional Notes
        grid.addWidget(QLabel("Audit Notes / Ref"), 3, 0)
        self.notes_input = QLineEdit()
        self.notes_input.setPlaceholderText("e.g. Audit note or ticket number")
        grid.addWidget(self.notes_input, 3, 1)

        # Delta Preview Label
        self.delta_label = QLabel("Adjustment Delta: 0.0 (No change)")
        self.delta_label.setStyleSheet("font-weight: 700; font-size: 13px; color: #64748B;")
        grid.addWidget(self.delta_label, 4, 0, 1, 2)

        layout.addLayout(grid)

        # Error notification
        self.error_label = QLabel("")
        self.error_label.setStyleSheet("color: #DC2626; font-size: 12px; font-weight: 500;")
        self.error_label.setWordWrap(True)
        layout.addWidget(self.error_label)

        # Dialog Buttons
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setProperty("class", "secondary-btn")
        self.cancel_btn.clicked.connect(self.reject)

        self.save_btn = QPushButton("Apply Adjustment")
        self.save_btn.setProperty("class", "primary-btn")
        self.save_btn.clicked.connect(self._on_save)

        btn_layout.addWidget(self.cancel_btn)
        btn_layout.addWidget(self.save_btn)
        layout.addLayout(btn_layout)

        self._update_delta_preview()

    def _update_delta_preview(self) -> None:
        target = Decimal(str(self.new_count_spin.value()))
        delta = target - self.product.stock_quantity

        if delta > Decimal("0.00"):
            self.delta_label.setText(f"Adjustment Delta: +{delta:g} {self.product.unit} (Addition / Found Stock)")
            self.delta_label.setStyleSheet("font-weight: 700; font-size: 13px; color: #0D9488;")
        elif delta < Decimal("0.00"):
            self.delta_label.setText(f"Adjustment Delta: {delta:g} {self.product.unit} (Reduction / Loss / Damage)")
            self.delta_label.setStyleSheet("font-weight: 700; font-size: 13px; color: #DC2626;")
        else:
            self.delta_label.setText("Adjustment Delta: 0.0 (Identical count)")
            self.delta_label.setStyleSheet("font-weight: 700; font-size: 13px; color: #64748B;")

    def _on_save(self) -> None:
        new_qty = self.new_count_spin.value()
        reason_type = self.reason_combo.currentText()
        notes = self.notes_input.text().strip()
        full_reason = f"{reason_type}: {notes}" if notes else reason_type

        try:
            self.inv_service.adjust_stock(
                product_id=self.product.product_id,
                new_quantity=new_qty,
                reason=full_reason,
                reference_id="AUDIT-RECON",
            )
            self.accept()
        except ValidationError as e:
            self.error_label.setText(str(e))


class InventoryView(QWidget):
    """Main view for stock auditing, alerts, receiving, and movement history."""

    inventory_changed = Signal()

    def __init__(
        self,
        inventory_service: InventoryService,
        product_service: ProductService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.inv_service = inventory_service
        self.prod_service = product_service

        self._setup_ui()
        self.refresh_inventory()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(14)

        # 1. Header Bar
        header_row = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(2)

        title = QLabel("Inventory & Stock Auditing")
        title.setObjectName("HeaderTitle")
        subtitle = QLabel("Track stock quantities, receive supplier shipments, reconcile inventory, and audit stock movements.")
        subtitle.setObjectName("HeaderSubtitle")
        title_col.addWidget(title)
        title_col.addWidget(subtitle)
        header_row.addLayout(title_col)
        header_row.addStretch()

        # Action Buttons
        self.receive_btn = QPushButton("📦  Receive Stock")
        self.receive_btn.setProperty("class", "primary-btn")
        self.receive_btn.clicked.connect(self._open_receive_dialog)

        self.refresh_btn = QPushButton("🔄  Refresh")
        self.refresh_btn.setProperty("class", "secondary-btn")
        self.refresh_btn.clicked.connect(self.refresh_inventory)

        header_row.addWidget(self.receive_btn)
        header_row.addWidget(self.refresh_btn)
        layout.addLayout(header_row)

        # 2. Metric KPI Cards Strip
        kpi_grid = QGridLayout()
        kpi_grid.setSpacing(10)

        self.kpi_total_items = self._create_kpi_card("Total Stocked Items", "0 Items", "#0F172A")
        self.kpi_low_stock = self._create_kpi_card("Low Stock Alerts", "0 Items", "#D97706")
        self.kpi_out_stock = self._create_kpi_card("Out of Stock", "0 Items", "#DC2626")
        self.kpi_cost_val = self._create_kpi_card("Asset Cost Valuation", "₹ 0.00", "#0D9488")

        kpi_grid.addWidget(self.kpi_total_items, 0, 0)
        kpi_grid.addWidget(self.kpi_low_stock, 0, 1)
        kpi_grid.addWidget(self.kpi_out_stock, 0, 2)
        kpi_grid.addWidget(self.kpi_cost_val, 0, 3)
        layout.addLayout(kpi_grid)

        # 3. Tabbed Container: Stock Overview vs Movement Log
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet("""
            QTabWidget::pane {
                border: 1px solid #E2E8F0;
                background: #FFFFFF;
                border-radius: 8px;
            }
            QTabBar::tab {
                background: #F1F5F9;
                color: #475569;
                font-weight: 600;
                padding: 10px 20px;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
                margin-right: 4px;
            }
            QTabBar::tab:selected {
                background: #FFFFFF;
                color: #0D9488;
                border-bottom: 2px solid #0D9488;
            }
        """)

        # Tab 1: Current Stock Overview
        stock_tab = QWidget()
        stock_tab_layout = QVBoxLayout(stock_tab)
        stock_tab_layout.setContentsMargins(16, 16, 16, 16)
        stock_tab_layout.setSpacing(12)

        # Filter Strip
        filter_row = QHBoxLayout()
        filter_row.setSpacing(10)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("🔍  Search item or barcode...")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self._apply_stock_filter)
        filter_row.addWidget(self.search_input, stretch=2)

        self.category_filter = QComboBox()
        self.category_filter.setMinimumWidth(180)
        self.category_filter.currentIndexChanged.connect(self._apply_stock_filter)
        filter_row.addWidget(self.category_filter, stretch=1)

        self.status_filter = QComboBox()
        self.status_filter.addItems([
            "All Stock Levels",
            "⚠️ Low Stock Alerts",
            "🛑 Out of Stock Only",
            "🟢 Healthy Stock",
        ])
        self.status_filter.currentIndexChanged.connect(self._apply_stock_filter)
        filter_row.addWidget(self.status_filter)

        stock_tab_layout.addLayout(filter_row)

        # Stock Table
        self.stock_table = QTableWidget()
        self.stock_table.setColumnCount(10)
        self.stock_table.setHorizontalHeaderLabels([
            "ID",
            "Barcode",
            "Product Name",
            "Category",
            "Current Stock",
            "Min Alert",
            "Status",
            "Expiry Date",
            "Asset Value (₹)",
            "Actions",
        ])
        header = self.stock_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.stock_table.setColumnWidth(0, 40)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.stock_table.setColumnWidth(1, 110)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.stock_table.setColumnWidth(3, 110)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.stock_table.setColumnWidth(4, 85)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        self.stock_table.setColumnWidth(5, 75)
        header.setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        self.stock_table.setColumnWidth(6, 85)
        header.setSectionResizeMode(7, QHeaderView.ResizeMode.Stretch)
        self.stock_table.setColumnWidth(7, 130)
        header.setSectionResizeMode(8, QHeaderView.ResizeMode.Stretch)
        self.stock_table.setColumnWidth(8, 90)
        header.setSectionResizeMode(9, QHeaderView.ResizeMode.Stretch)
        self.stock_table.setColumnWidth(9, 150)
        self.stock_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.stock_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.stock_table.setAlternatingRowColors(True)

        stock_tab_layout.addWidget(self.stock_table)
        self.tabs.addTab(stock_tab, "📦 Current Stock & Reorder Alerts")

        # Tab 2: Stock Movement Audit Log
        movements_tab = QWidget()
        move_layout = QVBoxLayout(movements_tab)
        move_layout.setContentsMargins(16, 16, 16, 16)
        move_layout.setSpacing(12)

        # Movements filter strip
        move_filter_row = QHBoxLayout()
        move_filter_row.setSpacing(10)

        move_filter_row.addWidget(QLabel("Filter by Movement Type:"))
        self.move_type_combo = QComboBox()
        self.move_type_combo.addItems([
            "All Types",
            "initial",
            "purchase",
            "adjustment",
            "sale",
            "return",
        ])
        self.move_type_combo.currentIndexChanged.connect(self._load_movement_log)
        move_filter_row.addWidget(self.move_type_combo)
        move_filter_row.addStretch()

        move_layout.addLayout(move_filter_row)

        # Movement Log Table
        self.move_table = QTableWidget()
        self.move_table.setColumnCount(9)
        self.move_table.setHorizontalHeaderLabels([
            "Log #",
            "Timestamp",
            "Product",
            "Category",
            "Type",
            "Change (Delta)",
            "Before",
            "After",
            "Audit Reason",
        ])
        move_header = self.move_table.horizontalHeader()
        move_header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.move_table.setColumnWidth(0, 55)
        move_header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.move_table.setColumnWidth(1, 135)
        move_header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        move_header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.move_table.setColumnWidth(3, 115)
        move_header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.move_table.setColumnWidth(4, 80)
        move_header.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        self.move_table.setColumnWidth(5, 90)
        move_header.setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        self.move_table.setColumnWidth(6, 70)
        move_header.setSectionResizeMode(7, QHeaderView.ResizeMode.Stretch)
        self.move_table.setColumnWidth(7, 70)
        move_header.setSectionResizeMode(8, QHeaderView.ResizeMode.Stretch)
        self.move_table.setColumnWidth(8, 150)
        self.move_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.move_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.move_table.setAlternatingRowColors(True)

        move_layout.addWidget(self.move_table)
        self.tabs.addTab(movements_tab, "📋 Stock Movement Audit Log")

        layout.addWidget(self.tabs)

    def _create_kpi_card(self, title: str, initial_value: str, color: str) -> QFrame:
        card = QFrame()
        card.setProperty("class", "metric-card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(4)

        t_lbl = QLabel(title)
        t_lbl.setProperty("class", "card-title")
        v_lbl = QLabel(initial_value)
        v_lbl.setProperty("class", "card-value")
        v_lbl.setStyleSheet(f"color: {color}; font-size: 18px;")

        layout.addWidget(t_lbl)
        layout.addWidget(v_lbl)
        card.value_label = v_lbl  # type: ignore
        return card

    def refresh_inventory(self) -> None:
        """Reload inventory summary, stock table, categories filter, and audit movements."""
        # 1. Update KPI Summary Cards
        summary = self.inv_service.get_inventory_summary()
        self.kpi_total_items.value_label.setText(f"{summary['total_items']} Items")  # type: ignore
        self.kpi_low_stock.value_label.setText(f"{summary['low_stock_count']} Alerts")  # type: ignore
        self.kpi_out_stock.value_label.setText(f"{summary['out_of_stock_count']} Items")  # type: ignore
        self.kpi_cost_val.value_label.setText(f"₹ {summary['total_cost_valuation']:,.2f}")  # type: ignore

        # 2. Refresh Category Filter
        curr_cat = self.category_filter.currentData()
        self.category_filter.blockSignals(True)
        self.category_filter.clear()
        self.category_filter.addItem("All Categories", None)
        for cat in self.prod_service.get_categories(active_only=True):
            self.category_filter.addItem(cat.name, cat.category_id)
        if curr_cat is not None:
            idx = self.category_filter.findData(curr_cat)
            if idx >= 0:
                self.category_filter.setCurrentIndex(idx)
        self.category_filter.blockSignals(False)

        # 3. Reload current tables
        self._apply_stock_filter()
        self._load_movement_log()

    def _apply_stock_filter(self) -> None:
        """Filter current stock table."""
        search = self.search_input.text().strip()
        cat_id = self.category_filter.currentData()
        status_idx = self.status_filter.currentIndex()

        status_map = {0: "all", 1: "low_stock", 2: "out_of_stock", 3: "healthy"}
        status_key = status_map.get(status_idx, "all")

        items = self.inv_service.get_inventory_items(
            search_term=search,
            category_id=cat_id,
            status_filter=status_key,
        )
        self._populate_stock_table(items)

    def _populate_stock_table(self, items: list[InventoryItem]) -> None:
        self.stock_table.setRowCount(len(items))

        for row, item in enumerate(items):
            # ID
            id_item = QTableWidgetItem(str(item.product_id))
            id_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            # Barcode
            bc_item = QTableWidgetItem(item.barcode or "—")
            bc_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            # Name
            name_item = QTableWidgetItem(item.name)
            name_item.setToolTip(f"{item.name}\nBarcode: {item.barcode or 'None'}\nStock: {item.stock_quantity:g} {item.unit}")

            # Category
            cat_item = QTableWidgetItem(item.category_name)
            cat_item.setToolTip(item.category_name)

            # Current Stock
            stock_str = f"{item.stock_quantity:g} {item.unit}"
            stock_item = QTableWidgetItem(stock_str)
            stock_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            # Min Alert Threshold
            min_item = QTableWidgetItem(f"{item.min_stock:g} {item.unit}")
            min_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            # Status Badge
            status_item = QTableWidgetItem(item.status_label)
            status_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            if item.stock_status == "out_of_stock":
                status_item.setForeground(Qt.GlobalColor.red)
            elif item.stock_status == "low_stock":
                status_item.setForeground(Qt.GlobalColor.darkYellow)
            else:
                status_item.setForeground(Qt.GlobalColor.darkGreen)

            # Expiry Badge
            exp_text = item.expiry_display_text
            exp_item = QTableWidgetItem(exp_text)
            exp_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            if item.expiry_status == "Expired":
                exp_item.setForeground(Qt.GlobalColor.red)
            elif item.expiry_status in ("Expires Today", "Expiring Soon"):
                exp_item.setForeground(Qt.GlobalColor.darkYellow)
            elif item.expiry_status == "Upcoming":
                exp_item.setForeground(Qt.GlobalColor.darkGreen)
            else:
                exp_item.setForeground(Qt.GlobalColor.gray)

            if item.expiry_date:
                exp_item.setToolTip(
                    f"Product: {item.name}\n"
                    f"Expiry Date: {item.expiry_date}\n"
                    f"Days Remaining: {item.days_until_expiry} days\n"
                    f"Status: {item.expiry_status}"
                )
            else:
                exp_item.setToolTip("No expiry date tracked for this item.")

            # Asset Value
            val_item = QTableWidgetItem(f"{item.cost_valuation:,.2f}")
            val_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            self.stock_table.setItem(row, 0, id_item)
            self.stock_table.setItem(row, 1, bc_item)
            self.stock_table.setItem(row, 2, name_item)
            self.stock_table.setItem(row, 3, cat_item)
            self.stock_table.setItem(row, 4, stock_item)
            self.stock_table.setItem(row, 5, min_item)
            self.stock_table.setItem(row, 6, status_item)
            self.stock_table.setItem(row, 7, exp_item)
            self.stock_table.setItem(row, 8, val_item)

            # Row Action Buttons
            action_widget = QWidget()
            action_layout = QHBoxLayout(action_widget)
            action_layout.setContentsMargins(4, 2, 4, 2)
            action_layout.setSpacing(6)

            rcv_btn = QPushButton("+ Receive")
            rcv_btn.setProperty("class", "table-btn")
            rcv_btn.clicked.connect(lambda _, pid=item.product_id: self._open_receive_dialog(pid))

            adj_btn = QPushButton("Reconcile")
            adj_btn.setProperty("class", "table-btn")
            adj_btn.clicked.connect(lambda _, itm=item: self._open_adjust_dialog(itm))

            action_layout.addWidget(rcv_btn)
            action_layout.addWidget(adj_btn)
            self.stock_table.setCellWidget(row, 9, action_widget)

    def _load_movement_log(self) -> None:
        """Fetch and populate stock movement history."""
        m_type = self.move_type_combo.currentText()
        type_filter = None if m_type == "All Types" else m_type
        movements = self.inv_service.get_stock_movements(movement_type=type_filter)

        self.move_table.setRowCount(len(movements))
        for row, m in enumerate(movements):
            id_item = QTableWidgetItem(f"#{m.movement_id}")
            id_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            time_item = QTableWidgetItem(m.created_at)
            name_item = QTableWidgetItem(m.product_name)
            cat_item = QTableWidgetItem(m.category_name)

            type_item = QTableWidgetItem(m.movement_type.upper())
            type_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            # Delta display (+ / -)
            delta_prefix = "+" if m.quantity_delta > Decimal("0.00") else ""
            delta_item = QTableWidgetItem(f"{delta_prefix}{m.quantity_delta:g}")
            delta_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            if m.quantity_delta > Decimal("0.00"):
                delta_item.setForeground(Qt.GlobalColor.darkGreen)
            elif m.quantity_delta < Decimal("0.00"):
                delta_item.setForeground(Qt.GlobalColor.red)

            prev_item = QTableWidgetItem(f"{m.previous_stock:g}")
            prev_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            new_item = QTableWidgetItem(f"{m.new_stock:g}")
            new_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            reason_text = f"{m.reason} ({m.reference_id})" if m.reference_id else m.reason
            reason_item = QTableWidgetItem(reason_text)

            self.move_table.setItem(row, 0, id_item)
            self.move_table.setItem(row, 1, time_item)
            self.move_table.setItem(row, 2, name_item)
            self.move_table.setItem(row, 3, cat_item)
            self.move_table.setItem(row, 4, type_item)
            self.move_table.setItem(row, 5, delta_item)
            self.move_table.setItem(row, 6, prev_item)
            self.move_table.setItem(row, 7, new_item)
            self.move_table.setItem(row, 8, reason_item)

    def _open_receive_dialog(self, product_id: int | None = None) -> None:
        dlg = ReceiveStockDialog(
            self.inv_service,
            self.prod_service,
            preselected_product_id=product_id,
            parent=self,
        )
        if dlg.exec():
            self.refresh_inventory()
            self.inventory_changed.emit()

    def _open_adjust_dialog(self, item: InventoryItem) -> None:
        dlg = AdjustStockDialog(self.inv_service, product=item, parent=self)
        if dlg.exec():
            self.refresh_inventory()
            self.inventory_changed.emit()
