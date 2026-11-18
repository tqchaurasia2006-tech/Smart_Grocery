"""Product and Category management user interface for Smart Grocery.

Provides catalog browsing, live filtering by name, barcode, and category,
product creation/editing dialogs with price margin calculations,
barcode generation helpers, and category administration.
"""

from datetime import date
from decimal import Decimal
import random
import time
from typing import Any

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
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

from barcode.label_generator import generate_ean13_code
from modules.product_service import Category, Product, ProductService, ValidationError


class CategoryManagementDialog(QDialog):
    """Modal dialog for managing catalog categories."""

    def __init__(self, product_service: ProductService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.service = product_service
        self.setWindowTitle("Manage Categories — Smart Grocery")
        self.resize(650, 450)
        self.setModal(True)

        self._selected_category_id: int | None = None
        self._setup_ui()
        self.load_categories()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(16)

        # Header
        header = QLabel("Catalog Categories")
        header.setStyleSheet("font-size: 18px; font-weight: 700; color: #0F172A;")
        sub = QLabel("Add, edit, or deactivate categories used to classify grocery stock.")
        sub.setStyleSheet("font-size: 12px; color: #64748B;")
        layout.addWidget(header)
        layout.addWidget(sub)

        # Splitter: Table on left, Form on right
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Category Table
        self.table = QTableWidget()
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels(["ID", "Category Name", "Status"])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.itemSelectionChanged.connect(self._on_table_selection_changed)
        splitter.addWidget(self.table)

        # Form Widget
        form_frame = QFrame()
        form_frame.setStyleSheet("background-color: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 8px; padding: 12px;")
        form_layout = QVBoxLayout(form_frame)
        form_layout.setSpacing(10)

        self.form_title = QLabel("Add New Category")
        self.form_title.setStyleSheet("font-weight: 700; color: #0F172A; font-size: 13px;")
        form_layout.addWidget(self.form_title)

        form_layout.addWidget(QLabel("Category Name *"))
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("e.g. Organic Spices")
        form_layout.addWidget(self.name_input)

        form_layout.addWidget(QLabel("Description (Optional)"))
        self.desc_input = QLineEdit()
        self.desc_input.setPlaceholderText("Brief description of items")
        form_layout.addWidget(self.desc_input)

        self.status_combo = QComboBox()
        self.status_combo.addItems(["Active", "Inactive"])
        form_layout.addWidget(QLabel("Status"))
        form_layout.addWidget(self.status_combo)

        self.error_label = QLabel("")
        self.error_label.setStyleSheet("color: #DC2626; font-size: 11px;")
        self.error_label.setWordWrap(True)
        form_layout.addWidget(self.error_label)

        # Button group
        btn_row = QHBoxLayout()
        self.save_btn = QPushButton("Save Category")
        self.save_btn.setProperty("class", "primary-btn")
        self.save_btn.clicked.connect(self._on_save_category)

        self.clear_btn = QPushButton("Clear")
        self.clear_btn.setProperty("class", "secondary-btn")
        self.clear_btn.clicked.connect(self._reset_form)

        btn_row.addWidget(self.save_btn)
        btn_row.addWidget(self.clear_btn)
        form_layout.addLayout(btn_row)

        form_layout.addStretch()
        splitter.addWidget(form_frame)
        splitter.setSizes([380, 270])

        layout.addWidget(splitter)

        # Close button
        close_btn = QPushButton("Done")
        close_btn.setProperty("class", "secondary-btn")
        close_btn.setFixedWidth(100)
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn, alignment=Qt.AlignmentFlag.AlignRight)

    def load_categories(self) -> None:
        """Fetch categories and populate table."""
        categories = self.service.get_categories(active_only=False)
        self.table.setRowCount(len(categories))
        for row, cat in enumerate(categories):
            id_item = QTableWidgetItem(str(cat.category_id))
            id_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            name_item = QTableWidgetItem(cat.name)
            name_item.setData(Qt.ItemDataRole.UserRole, cat.category_id)

            status_text = "Active" if cat.is_active else "Inactive"
            status_item = QTableWidgetItem(status_text)
            status_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            if not cat.is_active:
                status_item.setForeground(Qt.GlobalColor.gray)

            self.table.setItem(row, 0, id_item)
            self.table.setItem(row, 1, name_item)
            self.table.setItem(row, 2, status_item)

    def _on_table_selection_changed(self) -> None:
        """Load selected category details into edit form."""
        selected_rows = self.table.selectedItems()
        if not selected_rows:
            self._reset_form()
            return

        row = self.table.currentRow()
        cat_id_item = self.table.item(row, 0)
        if not cat_id_item:
            return

        cat_id = int(cat_id_item.text())
        categories = self.service.get_categories(active_only=False)
        cat = next((c for c in categories if c.category_id == cat_id), None)
        if cat:
            self._selected_category_id = cat.category_id
            self.form_title.setText(f"Edit Category (#{cat.category_id})")
            self.name_input.setText(cat.name)
            self.desc_input.setText(cat.description)
            self.status_combo.setCurrentText("Active" if cat.is_active else "Inactive")
            self.save_btn.setText("Update Category")
            self.error_label.setText("")

    def _reset_form(self) -> None:
        self._selected_category_id = None
        self.form_title.setText("Add New Category")
        self.name_input.clear()
        self.desc_input.clear()
        self.status_combo.setCurrentText("Active")
        self.save_btn.setText("Save Category")
        self.error_label.setText("")
        self.table.clearSelection()

    def _on_save_category(self) -> None:
        name = self.name_input.text().strip()
        desc = self.desc_input.text().strip()
        is_active = self.status_combo.currentText() == "Active"

        try:
            if self._selected_category_id is None:
                self.service.create_category(name=name, description=desc)
            else:
                self.service.update_category(
                    category_id=self._selected_category_id,
                    name=name,
                    description=desc,
                    is_active=is_active,
                )
            self.load_categories()
            self._reset_form()
        except ValidationError as e:
            self.error_label.setText(str(e))


class ProductDialog(QDialog):
    """Modal dialog for creating and editing a grocery product."""

    def __init__(
        self,
        product_service: ProductService,
        product: Product | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.service = product_service
        self.product = product
        self.is_edit_mode = product is not None

        title = f"Edit Product — {product.name}" if self.is_edit_mode else "Add New Product"
        self.setWindowTitle(f"{title} — Smart Grocery")
        self.setMinimumWidth(560)
        self.setModal(True)

        self._setup_ui()
        if self.is_edit_mode and product:
            self._populate_fields(product)
        else:
            self._update_margin()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(16)

        # Header
        header = QLabel("Edit Product Details" if self.is_edit_mode else "Register New Product")
        header.setStyleSheet("font-size: 18px; font-weight: 700; color: #0F172A;")
        sub = QLabel("Fill in product catalog information, pricing, and stock alert levels.")
        sub.setStyleSheet("font-size: 12px; color: #64748B;")
        layout.addWidget(header)
        layout.addWidget(sub)

        # Form Grid
        grid = QGridLayout()
        grid.setSpacing(12)

        # 1. Product Name
        grid.addWidget(QLabel("Product Name *"), 0, 0)
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("e.g. Fortune Sunlite Sunflower Oil 1L")
        grid.addWidget(self.name_input, 0, 1, 1, 2)

        # 2. Category
        grid.addWidget(QLabel("Category *"), 1, 0)
        cat_row = QHBoxLayout()
        self.category_combo = QComboBox()
        self.categories = self.service.get_categories(active_only=True)
        for cat in self.categories:
            self.category_combo.addItem(cat.name, cat.category_id)
        cat_row.addWidget(self.category_combo, stretch=1)

        self.add_cat_btn = QPushButton("+ New")
        self.add_cat_btn.setProperty("class", "secondary-btn")
        self.add_cat_btn.clicked.connect(self._open_category_manager)
        cat_row.addWidget(self.add_cat_btn)
        grid.addLayout(cat_row, 1, 1, 1, 2)

        # 3. Barcode
        grid.addWidget(QLabel("Barcode / EAN"), 2, 0)
        bc_row = QHBoxLayout()
        self.barcode_input = QLineEdit()
        self.barcode_input.setPlaceholderText("Scan code or leave empty to generate")
        bc_row.addWidget(self.barcode_input, stretch=1)

        self.generate_bc_btn = QPushButton("Generate")
        self.generate_bc_btn.setProperty("class", "secondary-btn")
        self.generate_bc_btn.clicked.connect(self._generate_random_barcode)
        bc_row.addWidget(self.generate_bc_btn)
        grid.addLayout(bc_row, 2, 1, 1, 2)

        # 4. Unit of Measurement
        grid.addWidget(QLabel("Unit"), 3, 0)
        self.unit_combo = QComboBox()
        self.unit_combo.addItems(["pcs", "kg", "g", "pack", "liter", "ml", "box", "bottle", "dozen"])
        grid.addWidget(self.unit_combo, 3, 1, 1, 2)

        # 5. Purchase Price & Selling Price
        grid.addWidget(QLabel("Purchase Price (₹) *"), 4, 0)
        self.purchase_input = QLineEdit()
        self.purchase_input.setPlaceholderText("0.00")
        self.purchase_input.textChanged.connect(self._update_margin)
        grid.addWidget(self.purchase_input, 4, 1)

        grid.addWidget(QLabel("Selling Price (₹) *"), 4, 2)
        self.selling_input = QLineEdit()
        self.selling_input.setPlaceholderText("0.00")
        self.selling_input.textChanged.connect(self._update_margin)
        grid.addWidget(self.selling_input, 4, 3)

        # Margin Display Indicator
        self.margin_label = QLabel("Margin: ₹ 0.00 (0.0%)")
        self.margin_label.setStyleSheet("font-size: 11px; font-weight: 600; color: #0D9488;")
        grid.addWidget(self.margin_label, 5, 1, 1, 3)

        # 6. Initial Stock / Minimum Stock
        grid.addWidget(QLabel("Initial Stock Quantity"), 6, 0)
        self.stock_spin = QDoubleSpinBox()
        self.stock_spin.setRange(0.0, 999999.0)
        self.stock_spin.setDecimals(2)
        self.stock_spin.setValue(0.0)
        if self.is_edit_mode:
            self.stock_spin.setEnabled(False)
            self.stock_spin.setToolTip("Current stock is managed through stock movements and inventory adjustments.")
        grid.addWidget(self.stock_spin, 6, 1)

        grid.addWidget(QLabel("Min Stock Threshold"), 6, 2)
        self.min_stock_spin = QDoubleSpinBox()
        self.min_stock_spin.setRange(0.0, 999999.0)
        self.min_stock_spin.setDecimals(2)
        self.min_stock_spin.setValue(5.0)
        grid.addWidget(self.min_stock_spin, 6, 3)

        # 7. Expiry Tracking
        grid.addWidget(QLabel("Expiry Tracking"), 7, 0)
        exp_row = QHBoxLayout()
        exp_row.setSpacing(8)

        self.has_expiry_check = QCheckBox("Track Expiry Date")
        self.has_expiry_check.toggled.connect(self._on_expiry_toggled)
        exp_row.addWidget(self.has_expiry_check)

        self.expiry_date_edit = QDateEdit()
        self.expiry_date_edit.setCalendarPopup(True)
        self.expiry_date_edit.setDisplayFormat("yyyy-MM-dd")
        self.expiry_date_edit.setDate(QDate.currentDate().addDays(30))
        self.expiry_date_edit.setEnabled(False)
        self.expiry_date_edit.dateChanged.connect(self._update_expiry_preview)
        exp_row.addWidget(self.expiry_date_edit)

        self.clear_expiry_btn = QPushButton("Clear")
        self.clear_expiry_btn.setProperty("class", "secondary-btn")
        self.clear_expiry_btn.setFixedHeight(28)
        self.clear_expiry_btn.clicked.connect(lambda: self.has_expiry_check.setChecked(False))
        exp_row.addWidget(self.clear_expiry_btn)

        grid.addLayout(exp_row, 7, 1, 1, 3)

        # Expiry Live Preview Indicator
        self.expiry_preview_label = QLabel("No expiry date set (non-perishable item)")
        self.expiry_preview_label.setStyleSheet("font-size: 11px; font-weight: 600; color: #64748B;")
        grid.addWidget(self.expiry_preview_label, 8, 1, 1, 3)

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

        self.save_btn = QPushButton("Save Product")
        self.save_btn.setProperty("class", "primary-btn")
        self.save_btn.clicked.connect(self._on_save)

        btn_layout.addWidget(self.cancel_btn)
        btn_layout.addWidget(self.save_btn)
        layout.addLayout(btn_layout)

    def _on_expiry_toggled(self, checked: bool) -> None:
        self.expiry_date_edit.setEnabled(checked)
        self._update_expiry_preview()

    def _update_expiry_preview(self) -> None:
        """Dynamically calculate and render live remaining days and status badge."""
        if not self.has_expiry_check.isChecked():
            self.expiry_preview_label.setText("No expiry date set (non-perishable item)")
            self.expiry_preview_label.setStyleSheet("font-size: 11px; font-weight: 600; color: #64748B;")
            return

        qd = self.expiry_date_edit.date()
        exp_d = date(qd.year(), qd.month(), qd.day())
        today = date.today()
        days = (exp_d - today).days

        if days < 0:
            self.expiry_preview_label.setText(f"❌ Expired ({abs(days)} days ago)")
            self.expiry_preview_label.setStyleSheet("font-size: 11px; font-weight: 700; color: #DC2626;")
        elif days == 0:
            self.expiry_preview_label.setText("⚠️ Expires Today (0 days remaining)")
            self.expiry_preview_label.setStyleSheet("font-size: 11px; font-weight: 700; color: #EA580C;")
        elif days <= 7:
            self.expiry_preview_label.setText(f"⚠️ Expiring Soon ({days} days remaining)")
            self.expiry_preview_label.setStyleSheet("font-size: 11px; font-weight: 700; color: #D97706;")
        else:
            self.expiry_preview_label.setText(f"✅ Upcoming ({days} days remaining)")
            self.expiry_preview_label.setStyleSheet("font-size: 11px; font-weight: 700; color: #059669;")

    def _populate_fields(self, product: Product) -> None:
        self.name_input.setText(product.name)
        index = self.category_combo.findData(product.category_id)
        if index >= 0:
            self.category_combo.setCurrentIndex(index)
        self.barcode_input.setText(product.barcode or "")
        unit_idx = self.unit_combo.findText(product.unit)
        if unit_idx >= 0:
            self.unit_combo.setCurrentIndex(unit_idx)
        self.purchase_input.setText(str(product.purchase_price))
        self.selling_input.setText(str(product.selling_price))
        self.stock_spin.setValue(float(product.stock_quantity))
        self.min_stock_spin.setValue(float(product.min_stock))
        self._update_margin()

        if product.expiry_date and str(product.expiry_date).strip():
            qd = QDate.fromString(str(product.expiry_date).strip()[:10], "yyyy-MM-dd")
            if qd.isValid():
                self.expiry_date_edit.setDate(qd)
                self.has_expiry_check.setChecked(True)
                self.expiry_date_edit.setEnabled(True)
            else:
                self.has_expiry_check.setChecked(False)
                self.expiry_date_edit.setEnabled(False)
        else:
            self.has_expiry_check.setChecked(False)
            self.expiry_date_edit.setEnabled(False)
        self._update_expiry_preview()

    def _update_margin(self) -> None:
        """Calculate and display gross margin live as prices are typed."""
        try:
            buy_str = self.purchase_input.text().strip()
            sell_str = self.selling_input.text().strip()
            if not buy_str or not sell_str:
                self.margin_label.setText("Margin: —")
                return

            buy = Decimal(buy_str)
            sell = Decimal(sell_str)
            margin = sell - buy
            if sell > Decimal("0.00"):
                pct = ((margin / sell) * Decimal("100")).quantize(Decimal("0.1"))
                color = "#0D9488" if margin >= Decimal("0.00") else "#DC2626"
                self.margin_label.setStyleSheet(f"font-size: 11px; font-weight: 600; color: {color};")
                self.margin_label.setText(f"Profit Margin: ₹ {margin:,.2f} ({pct}%)")
            else:
                self.margin_label.setText("Margin: ₹ 0.00")
        except (InvalidOperation, ValueError):
            self.margin_label.setText("Margin: Invalid price entry")

    def _generate_random_barcode(self) -> None:
        """Generate a valid 13-digit EAN-13 barcode with verified check digit."""
        code = generate_ean13_code(country_prefix="890")
        self.barcode_input.setText(code)

    def _open_category_manager(self) -> None:
        dlg = CategoryManagementDialog(self.service, parent=self)
        if dlg.exec():
            # Refresh categories combo
            current_id = self.category_combo.currentData()
            self.category_combo.clear()
            self.categories = self.service.get_categories(active_only=True)
            for cat in self.categories:
                self.category_combo.addItem(cat.name, cat.category_id)
            idx = self.category_combo.findData(current_id)
            if idx >= 0:
                self.category_combo.setCurrentIndex(idx)

    def _on_save(self) -> None:
        name = self.name_input.text().strip()
        cat_id = self.category_combo.currentData()
        barcode = self.barcode_input.text().strip() or None
        unit = self.unit_combo.currentText()
        purchase_str = self.purchase_input.text().strip()
        selling_str = self.selling_input.text().strip()
        stock = self.stock_spin.value()
        min_stock = self.min_stock_spin.value()

        expiry_val = (
            self.expiry_date_edit.date().toString("yyyy-MM-dd")
            if self.has_expiry_check.isChecked()
            else None
        )

        if not cat_id:
            self.error_label.setText("Please select or create a category.")
            return

        try:
            if self.is_edit_mode and self.product:
                self.product = self.service.update_product(
                    product_id=self.product.product_id,
                    name=name,
                    category_id=cat_id,
                    purchase_price=purchase_str,
                    selling_price=selling_str,
                    barcode=barcode,
                    unit=unit,
                    min_stock=min_stock,
                    expiry_date=expiry_val,
                )
            else:
                self.product = self.service.create_product(
                    name=name,
                    category_id=cat_id,
                    purchase_price=purchase_str,
                    selling_price=selling_str,
                    barcode=barcode,
                    unit=unit,
                    initial_stock=stock,
                    min_stock=min_stock,
                    expiry_date=expiry_val,
                )
            self.accept()
        except ValidationError as e:
            self.error_label.setText(str(e))


class ProductsView(QWidget):
    """Main view for managing products and categories."""

    # Signal emitted when catalog changes so dashboard can refresh summary cards
    catalog_changed = Signal()

    def __init__(self, product_service: ProductService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.service = product_service

        self._setup_ui()
        self.refresh_catalog()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(14)

        # 1. Header Bar
        header_row = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(4)

        title = QLabel("Product & Category Management")
        title.setObjectName("HeaderTitle")
        subtitle = QLabel("Maintain grocery catalog items, barcodes, pricing, and stock alert levels.")
        subtitle.setObjectName("HeaderSubtitle")
        title_col.addWidget(title)
        title_col.addWidget(subtitle)
        header_row.addLayout(title_col)
        header_row.addStretch()

        # Action Buttons
        self.add_product_btn = QPushButton("➕  Add Product")
        self.add_product_btn.setProperty("class", "primary-btn")
        self.add_product_btn.clicked.connect(self._open_add_product_dialog)

        self.manage_cats_btn = QPushButton("🏷️  Manage Categories")
        self.manage_cats_btn.setProperty("class", "secondary-btn")
        self.manage_cats_btn.clicked.connect(self._open_category_manager)

        self.refresh_btn = QPushButton("🔄  Refresh")
        self.refresh_btn.setProperty("class", "secondary-btn")
        self.refresh_btn.clicked.connect(self.refresh_catalog)

        header_row.addWidget(self.add_product_btn)
        header_row.addWidget(self.manage_cats_btn)
        header_row.addWidget(self.refresh_btn)
        layout.addLayout(header_row)

        # 2. Filter & Search Strip
        filter_card = QFrame()
        filter_card.setProperty("class", "section-card")
        filter_card.setStyleSheet("padding: 12px 16px; border-radius: 8px;")
        filter_layout = QHBoxLayout(filter_card)
        filter_layout.setContentsMargins(0, 0, 0, 0)
        filter_layout.setSpacing(12)

        # Search box
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("🔍  Search by product name or barcode...")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self._apply_filter)
        filter_layout.addWidget(self.search_input, stretch=2)

        # Category filter
        self.category_filter = QComboBox()
        self.category_filter.setMinimumWidth(180)
        self.category_filter.currentIndexChanged.connect(self._apply_filter)
        filter_layout.addWidget(self.category_filter, stretch=1)

        # Status filter
        self.status_filter = QComboBox()
        self.status_filter.addItems(["Active Products Only", "All (Including Deactivated)"])
        self.status_filter.currentIndexChanged.connect(self._apply_filter)
        filter_layout.addWidget(self.status_filter)

        layout.addWidget(filter_card)

        # 3. Status count strip
        count_row = QHBoxLayout()
        self.count_label = QLabel("Showing 0 products")
        self.count_label.setStyleSheet("color: #64748B; font-size: 12px; font-weight: 500;")
        count_row.addWidget(self.count_label)
        count_row.addStretch()
        layout.addLayout(count_row)

        # 4. Catalog Table
        self.table = QTableWidget()
        self.table.setColumnCount(12)
        self.table.setHorizontalHeaderLabels([
            "ID",
            "Barcode",
            "Product Name",
            "Category",
            "Unit",
            "Buy (₹)",
            "Sell (₹)",
            "Stock",
            "Min Stock",
            "Expiry Date",
            "Status",
            "Actions",
        ])

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(0, 40)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(1, 110)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)  # Product Name stretches
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(3, 115)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(4, 50)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(5, 75)
        header.setSectionResizeMode(6, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(6, 75)
        header.setSectionResizeMode(7, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(7, 75)
        header.setSectionResizeMode(8, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(8, 65)
        header.setSectionResizeMode(9, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(9, 130)
        header.setSectionResizeMode(10, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(10, 70)
        header.setSectionResizeMode(11, QHeaderView.ResizeMode.Fixed)   # Actions fixed
        self.table.setColumnWidth(11, 140)

        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.doubleClicked.connect(self._on_row_double_clicked)

        layout.addWidget(self.table)

    def refresh_categories_filter(self) -> None:
        """Populate category filter dropdown."""
        current_cat_id = self.category_filter.currentData()
        self.category_filter.blockSignals(True)
        self.category_filter.clear()
        self.category_filter.addItem("All Categories", None)

        categories = self.service.get_categories(active_only=True)
        for cat in categories:
            self.category_filter.addItem(cat.name, cat.category_id)

        if current_cat_id is not None:
            idx = self.category_filter.findData(current_cat_id)
            if idx >= 0:
                self.category_filter.setCurrentIndex(idx)
        self.category_filter.blockSignals(False)

    def refresh_catalog(self) -> None:
        """Reload categories and products from the database."""
        self.refresh_categories_filter()
        self._apply_filter()

    def _apply_filter(self) -> None:
        """Query products matching search term, category, and status filters."""
        search_text = self.search_input.text().strip()
        cat_id = self.category_filter.currentData()
        active_only = self.status_filter.currentIndex() == 0

        products = self.service.get_products(
            search_term=search_text,
            category_id=cat_id,
            active_only=active_only,
        )

        low_stock_count = sum(1 for p in products if p.is_low_stock)
        expired_count = sum(1 for p in products if p.expiry_status == "Expired")
        expiring_soon_count = sum(1 for p in products if p.expiry_status in ("Expires Today", "Expiring Soon"))

        msg = f"Showing {len(products)} products"
        if low_stock_count > 0:
            msg += f" • ⚠️ {low_stock_count} low-stock alerts"
        if expired_count > 0:
            msg += f" • ❌ {expired_count} expired"
        if expiring_soon_count > 0:
            msg += f" • ⏳ {expiring_soon_count} expiring soon"
        self.count_label.setText(msg)

        self._populate_table(products)

    def _populate_table(self, products: list[Product]) -> None:
        """Populate the QTableWidget with product rows."""
        self.table.setRowCount(len(products))

        for row, prod in enumerate(products):
            # 0. ID
            id_item = QTableWidgetItem(str(prod.product_id))
            id_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            # 1. Barcode
            bc_text = prod.barcode or "—"
            bc_item = QTableWidgetItem(bc_text)
            bc_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            if not prod.barcode:
                bc_item.setForeground(Qt.GlobalColor.gray)

            # 2. Product Name
            name_item = QTableWidgetItem(prod.name)
            name_item.setData(Qt.ItemDataRole.UserRole, prod.product_id)
            name_item.setToolTip(f"{prod.name}\nBarcode: {bc_text}\nStock: {prod.stock_quantity:g} {prod.unit}")
            if not prod.is_active:
                name_item.setForeground(Qt.GlobalColor.gray)

            # 3. Category
            cat_item = QTableWidgetItem(prod.category_name)
            cat_item.setToolTip(prod.category_name)

            # 4. Unit
            unit_item = QTableWidgetItem(prod.unit)
            unit_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            # 5. Purchase Price
            buy_item = QTableWidgetItem(f"{prod.purchase_price:,.2f}")
            buy_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            # 6. Selling Price
            sell_item = QTableWidgetItem(f"{prod.selling_price:,.2f}")
            sell_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            # 7. Stock Quantity (Highlight if low stock)
            stock_str = f"{prod.stock_quantity:g} {prod.unit}"
            if prod.is_low_stock:
                stock_str = f"⚠️ {stock_str}"
            stock_item = QTableWidgetItem(stock_str)
            stock_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            if prod.is_low_stock:
                stock_item.setForeground(Qt.GlobalColor.red)

            # 8. Minimum Stock
            min_item = QTableWidgetItem(f"{prod.min_stock:g}")
            min_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            # 9. Expiry Date
            exp_text = prod.expiry_display_text
            exp_item = QTableWidgetItem(exp_text)
            exp_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            if prod.expiry_status == "Expired":
                exp_item.setForeground(Qt.GlobalColor.red)
            elif prod.expiry_status in ("Expires Today", "Expiring Soon"):
                exp_item.setForeground(Qt.GlobalColor.darkYellow)
            elif prod.expiry_status == "Upcoming":
                exp_item.setForeground(Qt.GlobalColor.darkGreen)
            else:
                exp_item.setForeground(Qt.GlobalColor.gray)

            if prod.expiry_date:
                exp_item.setToolTip(
                    f"Product: {prod.name}\n"
                    f"Expiry Date: {prod.expiry_date}\n"
                    f"Days Remaining: {prod.days_until_expiry} days\n"
                    f"Status: {prod.expiry_status}"
                )
            else:
                exp_item.setToolTip("No expiry date tracked for this item.")

            # 10. Status
            status_str = "Active" if prod.is_active else "Inactive"
            status_item = QTableWidgetItem(status_str)
            status_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            if not prod.is_active:
                status_item.setForeground(Qt.GlobalColor.gray)

            self.table.setItem(row, 0, id_item)
            self.table.setItem(row, 1, bc_item)
            self.table.setItem(row, 2, name_item)
            self.table.setItem(row, 3, cat_item)
            self.table.setItem(row, 4, unit_item)
            self.table.setItem(row, 5, buy_item)
            self.table.setItem(row, 6, sell_item)
            self.table.setItem(row, 7, stock_item)
            self.table.setItem(row, 8, min_item)
            self.table.setItem(row, 9, exp_item)
            self.table.setItem(row, 10, status_item)

            # 11. Action Buttons Container
            action_widget = QWidget()
            action_layout = QHBoxLayout(action_widget)
            action_layout.setContentsMargins(4, 2, 4, 2)
            action_layout.setSpacing(6)

            edit_btn = QPushButton("Edit")
            edit_btn.setProperty("class", "table-btn")
            edit_btn.clicked.connect(lambda _, p=prod: self._open_edit_product_dialog(p))
            action_layout.addWidget(edit_btn)

            if prod.is_active:
                deact_btn = QPushButton("Deactivate")
                deact_btn.setProperty("class", "table-btn-danger")
                deact_btn.clicked.connect(lambda _, p=prod: self._toggle_product_status(p, deactivate=True))
                action_layout.addWidget(deact_btn)
            else:
                react_btn = QPushButton("Reactivate")
                react_btn.setProperty("class", "table-btn")
                react_btn.clicked.connect(lambda _, p=prod: self._toggle_product_status(p, deactivate=False))
                action_layout.addWidget(react_btn)

            self.table.setCellWidget(row, 11, action_widget)

    def _open_add_product_dialog(self) -> None:
        dlg = ProductDialog(self.service, parent=self)
        if dlg.exec():
            self.refresh_catalog()
            self.catalog_changed.emit()

    def _open_edit_product_dialog(self, product: Product) -> None:
        dlg = ProductDialog(self.service, product=product, parent=self)
        if dlg.exec():
            self.refresh_catalog()
            self.catalog_changed.emit()

    def _on_row_double_clicked(self) -> None:
        row = self.table.currentRow()
        name_item = self.table.item(row, 2)
        if name_item:
            prod_id = name_item.data(Qt.ItemDataRole.UserRole)
            prod = self.service.get_product_by_id(prod_id)
            if prod:
                self._open_edit_product_dialog(prod)

    def _toggle_product_status(self, product: Product, deactivate: bool) -> None:
        action = "deactivate" if deactivate else "reactivate"
        confirm = QMessageBox.question(
            self,
            f"Confirm Product {action.capitalize()}",
            f"Are you sure you want to {action} '{product.name}'?\n\n"
            + (
                "Deactivated products cannot be added to point-of-sale carts, but historical sales invoices will remain intact."
                if deactivate
                else "The product will be restored to the active catalog and POS checkout."
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )

        if confirm == QMessageBox.StandardButton.Yes:
            if deactivate:
                self.service.deactivate_product(product.product_id)
            else:
                self.service.reactivate_product(product.product_id)
            self.refresh_catalog()
            self.catalog_changed.emit()

    def _open_category_manager(self) -> None:
        dlg = CategoryManagementDialog(self.service, parent=self)
        if dlg.exec():
            self.refresh_catalog()
            self.catalog_changed.emit()
