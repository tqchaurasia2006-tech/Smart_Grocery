"""AI Demand Forecasting and Smart Replenishment Advisor user interface for Smart Grocery.

Provides moving-average consumption tracking, scikit-learn trend modeling, safety stock
calculations, stockout risk alerts, one-click human-approved restocking, and an offline
natural-language shop-owner assistant.
"""

from decimal import Decimal
from typing import Any

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
import matplotlib.ticker as ticker
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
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
    QSpinBox,
    QSplitter,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ai.assistant_service import ShopOwnerAssistant
from ai.forecasting_service import (
    DemandForecast,
    DemandForecastingService,
    StockRiskLevel,
)
from database.connection import DatabaseManager
from database.repository import get_setting
from modules.inventory_service import InventoryService
from modules.product_service import ProductService
from ui.inventory_view import ReceiveStockDialog


class AIForecastingView(QWidget):
    """Predictive inventory intelligence and conversational assistant for store owners."""

    # Signal emitted when a human owner approves and commits a restocking inward
    inventory_replenished = Signal()

    def __init__(
        self,
        db_manager: DatabaseManager,
        product_service: ProductService,
        inventory_service: InventoryService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.db_manager = db_manager
        self.prod_service = product_service
        self.inv_service = inventory_service

        self.forecasting_service = DemandForecastingService(self.db_manager)
        self.assistant = ShopOwnerAssistant(self.db_manager)

        self._selected_forecast: DemandForecast | None = None
        self._cached_forecasts: list[DemandForecast] = []

        self._setup_ui()
        self.refresh_forecasts()

    def _setup_ui(self) -> None:
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)

        scroll_area = QScrollArea(self)
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)

        container = QWidget()
        self.main_layout = QVBoxLayout(container)
        self.main_layout.setContentsMargins(20, 16, 20, 16)
        self.main_layout.setSpacing(12)

        # 1. Header & Lead Time Toolbar
        self._build_header(self.main_layout)

        # 2. Executive Forecast KPI Cards Strip
        self._build_kpi_strip(self.main_layout)

        # 3. Main Tabbed Workspace (Replenishment Advisor & AI Assistant)
        self._build_tabs(self.main_layout)

        scroll_area.setWidget(container)
        outer_layout.addWidget(scroll_area)

    def _build_header(self, layout: QVBoxLayout) -> None:
        header_row = QHBoxLayout()
        header_row.setSpacing(12)

        # Title column
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title = QLabel("AI Demand Forecasting & Store Assistant")
        title.setObjectName("HeaderTitle")
        subtitle = QLabel("Predictive consumption velocity, intelligent reorder points, stockout risk alerts, and offline AI store assistant.")
        subtitle.setObjectName("HeaderSubtitle")
        title_col.addWidget(title)
        title_col.addWidget(subtitle)
        header_row.addLayout(title_col)

        header_row.addStretch()

        # Lead Time Control
        lt_box = QHBoxLayout()
        lt_box.setSpacing(6)
        lt_label = QLabel("Supplier Lead Time:")
        lt_label.setStyleSheet("color: #475569; font-weight: 600; font-size: 12px;")
        self.lead_time_spin = QSpinBox()
        self.lead_time_spin.setRange(1, 30)
        self.lead_time_spin.setValue(3)
        self.lead_time_spin.setSuffix(" days")
        self.lead_time_spin.setFixedWidth(90)
        self.lead_time_spin.valueChanged.connect(self.refresh_forecasts)
        lt_box.addWidget(lt_label)
        lt_box.addWidget(self.lead_time_spin)
        header_row.addLayout(lt_box)

        # Recalculate Button
        self.refresh_btn = QPushButton("🔄  Recalculate AI")
        self.refresh_btn.setProperty("class", "secondary-btn")
        self.refresh_btn.clicked.connect(self.refresh_forecasts)
        header_row.addWidget(self.refresh_btn)

        layout.addLayout(header_row)

    def _build_kpi_strip(self, layout: QVBoxLayout) -> None:
        kpi_grid = QGridLayout()
        kpi_grid.setSpacing(12)

        self.card_urgent = self._create_kpi_card("Urgent Replenishment", "0 SKUs", "Critical runout or out-of-stock", "#DC2626")
        self.card_budget = self._create_kpi_card("Est. Restock Budget", "₹ 0.00", "Capital needed to restore buffers", "#D97706")
        self.card_healthy = self._create_kpi_card("Optimal Inventory", "0 SKUs", "Stock safely covers demand", "#059669")
        self.card_overstock = self._create_kpi_card("Overstocked Items", "0 SKUs", "Excess capital tied up >45 days", "#2563EB")

        kpi_grid.addWidget(self.card_urgent, 0, 0)
        kpi_grid.addWidget(self.card_budget, 0, 1)
        kpi_grid.addWidget(self.card_healthy, 0, 2)
        kpi_grid.addWidget(self.card_overstock, 0, 3)

        layout.addLayout(kpi_grid)

    def _create_kpi_card(self, title: str, initial_value: str, subtext: str, color: str) -> QFrame:
        card = QFrame()
        card.setProperty("class", "metric-card")
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(14, 12, 14, 12)
        c_layout.setSpacing(4)

        title_lbl = QLabel(title.upper())
        title_lbl.setStyleSheet("color: #64748B; font-size: 10px; font-weight: 700; letter-spacing: 0.5px;")

        val_lbl = QLabel(initial_value)
        val_lbl.setStyleSheet(f"color: {color}; font-size: 20px; font-weight: 800;")
        card.value_label = val_lbl  # type: ignore[attr-defined]

        sub_lbl = QLabel(subtext)
        sub_lbl.setStyleSheet("color: #94A3B8; font-size: 11px;")

        c_layout.addWidget(title_lbl)
        c_layout.addWidget(val_lbl)
        c_layout.addWidget(sub_lbl)
        return card

    def _build_tabs(self, layout: QVBoxLayout) -> None:
        self.tabs = QTabWidget()
        self.tabs.setMinimumHeight(560)

        # Tab 1: Smart Replenishment Advisor
        self.advisor_tab = QWidget()
        self._build_advisor_tab(self.advisor_tab)
        self.tabs.addTab(self.advisor_tab, "📦  Smart Replenishment Advisor")

        # Tab 2: Offline AI Shop Assistant
        self.assistant_tab = QWidget()
        self._build_assistant_tab(self.assistant_tab)
        self.tabs.addTab(self.assistant_tab, "💬  AI Shop Assistant (Offline)")

        layout.addWidget(self.tabs)

    # ----------------------------------------------------------------------
    # Tab 1: Smart Replenishment Advisor (Vertically Organised)
    # Layout Hierarchy:
    # 1. First Section (Top): Filters & Recommendations Table (Full Width)
    # 2. Second Section (Middle): Selected SKU Replenishment Detail & Approval Card
    # 3. Third Section (Bottom): 7-Day Demand Forecast & Projection Chart
    # ----------------------------------------------------------------------
    def _build_advisor_tab(self, tab: QWidget) -> None:
        tab_layout = QVBoxLayout(tab)
        tab_layout.setContentsMargins(16, 16, 16, 16)
        tab_layout.setSpacing(16)

        # ------------------------------------------------------------------
        # Section 1: Replenishment Recommendations Table (Full Width)
        # ------------------------------------------------------------------
        sec1_frame = QFrame()
        sec1_frame.setProperty("class", "section-card")
        sec1_layout = QVBoxLayout(sec1_frame)
        sec1_layout.setContentsMargins(16, 14, 16, 14)
        sec1_layout.setSpacing(10)

        # Filter bar
        filter_bar = QHBoxLayout()
        filter_bar.setSpacing(10)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search products by name, category or barcode...")
        self.search_input.textChanged.connect(self._apply_table_filters)
        filter_bar.addWidget(self.search_input, 2)

        self.risk_filter_combo = QComboBox()
        self.risk_filter_combo.addItems([
            "All Products",
            "Action Required (Reorder/Critical/Out)",
            "Out of Stock",
            "Critical Runout",
            "Reorder Needed",
            "Optimal",
            "Overstocked",
        ])
        self.risk_filter_combo.currentIndexChanged.connect(self._apply_table_filters)
        filter_bar.addWidget(self.risk_filter_combo, 1)

        sec1_layout.addLayout(filter_bar)

        # Full-width Replenishment Table
        self.table = QTableWidget()
        self.table.setColumnCount(9)
        self.table.setHorizontalHeaderLabels([
            "Status",
            "Product Name",
            "Stock",
            "Daily Sales",
            "Trend",
            "Days Left",
            "Reorder Qty",
            "Est. Budget",
            "Human Approval",
        ])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(0, 105)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(2, 70)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(3, 75)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(4, 70)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(5, 75)
        self.table.horizontalHeader().setSectionResizeMode(6, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(6, 80)
        self.table.horizontalHeader().setSectionResizeMode(7, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(7, 85)
        self.table.horizontalHeader().setSectionResizeMode(8, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(8, 115)
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setFixedHeight(230)
        self.table.itemSelectionChanged.connect(self._on_table_row_selected)
        sec1_layout.addWidget(self.table)

        tab_layout.addWidget(sec1_frame)

        # ------------------------------------------------------------------
        # Section 2: Selected SKU Replenishment Detail & Approval Card
        # ------------------------------------------------------------------
        self.detail_frame = QFrame()
        self.detail_frame.setProperty("class", "section-card")
        detail_layout = QVBoxLayout(self.detail_frame)
        detail_layout.setContentsMargins(14, 10, 14, 10)
        detail_layout.setSpacing(6)

        self.insp_title = QLabel("Select a product to view AI demand forecast")
        self.insp_title.setStyleSheet("font-size: 14px; font-weight: 700; color: #0F172A;")
        detail_layout.addWidget(self.insp_title)

        self.insp_reasoning = QLabel("Select an item above to inspect its historical sales velocity, regression trend, and safety stock calculation.")
        self.insp_reasoning.setStyleSheet("color: #475569; font-size: 11.5px; line-height: 1.4; background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 6px; padding: 8px;")
        self.insp_reasoning.setWordWrap(True)
        detail_layout.addWidget(self.insp_reasoning)

        # Quick action row for approved restock
        action_strip = QHBoxLayout()
        action_strip.setSpacing(10)
        self.restock_summary_lbl = QLabel("")
        self.restock_summary_lbl.setStyleSheet("font-size: 11.5px; font-weight: 600; color: #0D9488;")
        action_strip.addWidget(self.restock_summary_lbl)
        action_strip.addStretch()

        self.approve_restock_btn = QPushButton("🛒  Approve & Receive Inward Stock")
        self.approve_restock_btn.setProperty("class", "primary-btn")
        self.approve_restock_btn.setFixedHeight(32)
        self.approve_restock_btn.clicked.connect(self._on_approve_restock_clicked)
        action_strip.addWidget(self.approve_restock_btn)
        detail_layout.addLayout(action_strip)

        tab_layout.addWidget(self.detail_frame)

        # ------------------------------------------------------------------
        # Section 3: 7-Day Demand Forecast & Projection Chart
        # ------------------------------------------------------------------
        self.proj_frame = QFrame()
        self.proj_frame.setProperty("class", "section-card")
        fc_layout = QVBoxLayout(self.proj_frame)
        fc_layout.setContentsMargins(14, 10, 14, 10)
        fc_layout.setSpacing(8)

        fc_hdr = QLabel("7-Day Forward Demand Projection & Regression Trend")
        fc_hdr.setStyleSheet("font-size: 13px; font-weight: 700; color: #0F172A;")
        fc_layout.addWidget(fc_hdr)

        # Projection Chart
        self.proj_fig = Figure(figsize=(8, 2.4), dpi=100)
        self.proj_fig.patch.set_facecolor("#FFFFFF")
        self.proj_canvas = FigureCanvasQTAgg(self.proj_fig)
        self.proj_canvas.setFixedHeight(200)
        self.proj_canvas.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Fixed)
        fc_layout.addWidget(self.proj_canvas)

        # 7-Day Projection Numbers Grid / Table
        self.proj_table = QTableWidget()
        self.proj_table.setColumnCount(7)
        self.proj_table.setRowCount(2)
        self.proj_table.setVerticalHeaderLabels(["Projected Demand", "Status"])
        self.proj_table.verticalHeader().setVisible(True)
        self.proj_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.proj_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.proj_table.setFixedHeight(80)
        fc_layout.addWidget(self.proj_table)

        tab_layout.addWidget(self.proj_frame)

    # ----------------------------------------------------------------------
    # Tab 2: Offline AI Shop Assistant
    # ----------------------------------------------------------------------
    def _build_assistant_tab(self, tab: QWidget) -> None:
        tab_layout = QVBoxLayout(tab)
        tab_layout.setContentsMargins(16, 16, 16, 16)
        tab_layout.setSpacing(12)

        # Notice Pill
        notice = QLabel("🔒 100% Offline AI Assistant — Operates purely on your local store database. Zero internet required.")
        notice.setStyleSheet("background: #ECFDF5; border: 1px solid #A7F3D0; color: #065F46; border-radius: 6px; padding: 6px 12px; font-weight: 600; font-size: 11px;")
        tab_layout.addWidget(notice)

        # Chat Conversation Scroll Area
        self.chat_scroll = QScrollArea()
        self.chat_scroll.setWidgetResizable(True)
        self.chat_scroll.setStyleSheet("background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 8px;")

        self.chat_container = QWidget()
        self.chat_layout = QVBoxLayout(self.chat_container)
        self.chat_layout.setContentsMargins(16, 16, 16, 16)
        self.chat_layout.setSpacing(12)
        self.chat_layout.addStretch()

        self.chat_scroll.setWidget(self.chat_container)
        tab_layout.addWidget(self.chat_scroll, 1)

        # Quick prompt action chips
        chips_layout = QHBoxLayout()
        chips_layout.setSpacing(8)

        prompts = [
            ("⚡ Today's Sales", "How much did we sell today?"),
            ("⚡ What should I reorder?", "What should I reorder today?"),
            ("⚡ Low Stock Items", "Which items are running low?"),
            ("⚡ Top 5 Products", "What are our top 5 products?"),
            ("⚡ Total Stock Valuation", "What is our total stock valuation?"),
            ("⚡ Peak Hours", "When is the store busiest?"),
        ]
        for label, full_prompt in prompts:
            chip_btn = QPushButton(label)
            chip_btn.setStyleSheet("""
                QPushButton {
                    background: #FFFFFF;
                    border: 1px solid #CBD5E1;
                    border-radius: 14px;
                    padding: 4px 10px;
                    font-size: 11px;
                    font-weight: 600;
                    color: #334155;
                }
                QPushButton:hover {
                    background: #F1F5F9;
                    border-color: #0D9488;
                    color: #0D9488;
                }
            """)
            chip_btn.clicked.connect(lambda _, p=full_prompt: self._send_prompt(p))
            chips_layout.addWidget(chip_btn)

        chips_layout.addStretch()
        tab_layout.addLayout(chips_layout)

        # Chat input bar
        input_row = QHBoxLayout()
        input_row.setSpacing(10)

        self.chat_input = QLineEdit()
        self.chat_input.setPlaceholderText("Ask the assistant about today's sales, low stock, reorder budget, or best sellers...")
        self.chat_input.setStyleSheet("""
            QLineEdit {
                background: #FFFFFF;
                border: 1px solid #CBD5E1;
                border-radius: 8px;
                padding: 10px 14px;
                font-size: 13px;
            }
            QLineEdit:focus {
                border-color: #0D9488;
            }
        """)
        self.chat_input.returnPressed.connect(self._handle_user_send)
        input_row.addWidget(self.chat_input, 1)

        self.send_btn = QPushButton("Send  💬")
        self.send_btn.setProperty("class", "primary-btn")
        self.send_btn.clicked.connect(self._handle_user_send)
        input_row.addWidget(self.send_btn)

        tab_layout.addLayout(input_row)

        # Add initial greeting bubble
        self._append_assistant_message(
            "Hello! I am your **Smart Grocery AI Assistant**. I can help you monitor daily turnover, "
            "inspect low stock, recommend replenishment quantities, and evaluate best sellers completely offline.\n\n"
            "Try clicking one of the suggested chips above or ask a question!"
        )

    # ----------------------------------------------------------------------
    # Controller & Data Refresh Logic
    # ----------------------------------------------------------------------
    def refresh_forecasts(self) -> None:
        """Recalculate demand velocity and safety stock for all active catalog products."""
        lead_time = self.lead_time_spin.value()

        with self.db_manager.read_only() as conn:
            currency = get_setting(conn, "currency_symbol", "₹")

        # 1. Update KPI Cards Strip
        kpis = self.forecasting_service.get_forecasting_kpis(lead_time_days=lead_time)
        urgent_total = kpis.out_of_stock_count + kpis.critical_count + kpis.reorder_needed_count

        self.card_urgent.value_label.setText(f"{urgent_total} SKUs")  # type: ignore[attr-defined]
        self.card_budget.value_label.setText(f"{currency} {kpis.total_reorder_investment:,.2f}")  # type: ignore[attr-defined]
        self.card_healthy.value_label.setText(f"{kpis.optimal_count} SKUs")  # type: ignore[attr-defined]
        self.card_overstock.value_label.setText(f"{kpis.overstocked_count} SKUs")  # type: ignore[attr-defined]

        # 2. Cache full forecasts
        self._cached_forecasts = self.forecasting_service.get_all_forecasts(lead_time_days=lead_time, filter_risk="all")

        # 3. Populate Table
        self._apply_table_filters()

    def _apply_table_filters(self) -> None:
        """Filter table rows by search text and risk level selection."""
        search_txt = self.search_input.text().strip().lower()
        risk_idx = self.risk_filter_combo.currentIndex()

        # Map combo index to filter
        # 0: All, 1: Action Required, 2: Out of Stock, 3: Critical Runout, 4: Reorder Needed, 5: Optimal, 6: Overstocked
        filtered: list[DemandForecast] = []
        for fc in self._cached_forecasts:
            if search_txt:
                if search_txt not in fc.product_name.lower() and search_txt not in fc.barcode.lower() and search_txt not in fc.category_name.lower():
                    continue

            if risk_idx == 1:  # Action Required
                if fc.risk_level not in (StockRiskLevel.OUT_OF_STOCK, StockRiskLevel.CRITICAL, StockRiskLevel.REORDER_NOW):
                    continue
            elif risk_idx == 2 and fc.risk_level != StockRiskLevel.OUT_OF_STOCK:
                continue
            elif risk_idx == 3 and fc.risk_level != StockRiskLevel.CRITICAL:
                continue
            elif risk_idx == 4 and fc.risk_level != StockRiskLevel.REORDER_NOW:
                continue
            elif risk_idx == 5 and fc.risk_level != StockRiskLevel.OPTIMAL:
                continue
            elif risk_idx == 6 and fc.risk_level != StockRiskLevel.OVERSTOCKED:
                continue

            filtered.append(fc)

        self._populate_table(filtered)

    def _populate_table(self, forecasts: list[DemandForecast]) -> None:
        with self.db_manager.read_only() as conn:
            currency = get_setting(conn, "currency_symbol", "₹")

        self.table.setRowCount(len(forecasts))
        for row, fc in enumerate(forecasts):
            # 0. Risk Badge
            badge_item = QTableWidgetItem(fc.risk_badge_text)
            badge_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            badge_item.setData(Qt.ItemDataRole.UserRole, fc.product_id)
            if fc.risk_level in (StockRiskLevel.OUT_OF_STOCK, StockRiskLevel.CRITICAL):
                badge_item.setForeground(Qt.GlobalColor.red)
            elif fc.risk_level == StockRiskLevel.REORDER_NOW:
                badge_item.setForeground(Qt.GlobalColor.darkYellow)
            elif fc.risk_level == StockRiskLevel.OVERSTOCKED:
                badge_item.setForeground(Qt.GlobalColor.blue)
            else:
                badge_item.setForeground(Qt.GlobalColor.darkGreen)
            self.table.setItem(row, 0, badge_item)

            # 1. Product Name & Category
            self.table.setItem(row, 1, QTableWidgetItem(f"{fc.product_name}\n[{fc.category_name}]"))

            # 2. Current Stock / Min
            self.table.setItem(row, 2, QTableWidgetItem(f"{fc.current_stock:,.1f} / {fc.min_stock:,.1f} {fc.unit}"))

            # 3. Average Daily Consumption (ADC)
            self.table.setItem(row, 3, QTableWidgetItem(f"{fc.avg_daily_sales:,.2f} {fc.unit}/d"))

            # 4. Trend
            trend_symbol = "↗ Accelerating" if fc.trend_direction == "accelerating" else ("↘ Declining" if fc.trend_direction == "declining" else "→ Steady")
            self.table.setItem(row, 4, QTableWidgetItem(trend_symbol))

            # 5. Days of Inventory Left
            days_str = f"{fc.days_of_stock_left:.1f} days" if fc.days_of_stock_left is not None else "—"
            self.table.setItem(row, 5, QTableWidgetItem(days_str))

            # 6. Suggested Reorder Quantity
            reorder_txt = f"{fc.suggested_reorder_qty:,.1f} {fc.unit}" if fc.suggested_reorder_qty > Decimal("0.00") else "0"
            self.table.setItem(row, 6, QTableWidgetItem(reorder_txt))

            # 7. Estimated Budget
            cost_txt = f"{currency} {fc.estimated_reorder_cost:,.2f}" if fc.estimated_reorder_cost > Decimal("0.00") else "—"
            self.table.setItem(row, 7, QTableWidgetItem(cost_txt))

            # 8. Human-Approval Action Button
            action_btn = QPushButton("🛒  Restock")
            action_btn.setProperty("class", "secondary-btn")
            action_btn.setStyleSheet("padding: 4px 8px; font-size: 11px;")
            action_btn.clicked.connect(lambda _, f=fc: self._prompt_human_approval_restock(f))
            self.table.setCellWidget(row, 8, action_btn)

        # Select first row if available
        if forecasts:
            self.table.selectRow(0)
        else:
            self._clear_inspector()

    def _on_table_row_selected(self) -> None:
        selected_rows = self.table.selectedItems()
        if not selected_rows:
            return

        row = selected_rows[0].row()
        badge_item = self.table.item(row, 0)
        if not badge_item:
            return

        prod_id = badge_item.data(Qt.ItemDataRole.UserRole)
        fc = next((f for f in self._cached_forecasts if f.product_id == prod_id), None)
        if fc:
            self._render_inspector(fc)

    def _render_inspector(self, fc: DemandForecast) -> None:
        self._selected_forecast = fc
        with self.db_manager.read_only() as conn:
            currency = get_setting(conn, "currency_symbol", "₹")

        self.insp_title.setText(f"Replenishment Analysis: {fc.product_name}")
        cover_str = f" | <b>Estimated Cover</b>: {fc.days_of_stock_left:.1f} days" if fc.days_of_stock_left is not None else ""
        self.insp_reasoning.setText(
            f"<b>Status: <font color='{fc.risk_color}'>{fc.risk_badge_text}</font></b> — {fc.ai_reasoning}<br/>"
            f"• <b>Current Stock</b>: {fc.current_stock} {fc.unit} (Safety Minimum: {fc.min_stock}) | "
            f"<b>Safety Stock Buffer</b>: {fc.safety_stock} {fc.unit} | "
            f"<b>Reorder Point (ROP)</b>: {fc.reorder_point} {fc.unit}<br/>"
            f"• <b>Daily Consumption Velocity</b>: {fc.avg_daily_sales:,.2f} {fc.unit}/day ({fc.trend_direction.capitalize()} trend){cover_str}"
        )

        if fc.suggested_reorder_qty > Decimal("0.00"):
            self.restock_summary_lbl.setText(
                f"Suggested Reorder: {fc.suggested_reorder_qty:,.1f} {fc.unit} • Est. Budget: {currency} {fc.estimated_reorder_cost:,.2f}"
            )
            self.approve_restock_btn.setEnabled(True)
            self.approve_restock_btn.setText(f"🛒  Approve & Restock {fc.suggested_reorder_qty:,.1f} {fc.unit}")
        else:
            self.restock_summary_lbl.setText("Inventory buffer is optimal. No replenishment needed currently.")
            self.approve_restock_btn.setEnabled(True)
            self.approve_restock_btn.setText("🛒  Receive Inward Stock Manually")

        # Render Projection Chart & Table
        data = self.forecasting_service.get_forward_projection_data(fc.product_id, days_ahead=7)

        # Update 7-Day Numbers Grid
        proj_dates = data.get("proj_dates", [])
        proj_vals = data.get("proj_values", [])
        if proj_dates:
            self.proj_table.setHorizontalHeaderLabels(proj_dates)
            for col_idx, (p_date, p_val) in enumerate(zip(proj_dates, proj_vals)):
                val_item = QTableWidgetItem(f"{p_val:,.1f} {fc.unit}")
                val_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                stat_item = QTableWidgetItem("Projected Demand")
                stat_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.proj_table.setItem(0, col_idx, val_item)
                self.proj_table.setItem(1, col_idx, stat_item)

        self.proj_fig.clear()
        ax = self.proj_fig.add_subplot(111)

        hist_dates = data["hist_dates"]
        hist_vals = data["hist_values"]
        all_dates = hist_dates + proj_dates
        all_x = list(range(len(all_dates)))

        # Plot historical bars
        x_hist = all_x[:len(hist_dates)]
        ax.bar(x_hist, hist_vals, color="#38BDF8", alpha=0.7, label="Past Sales", width=0.6)

        # Plot projected regression line
        x_proj = all_x[len(hist_dates):]
        if x_hist and x_proj:
            line_x = [x_hist[-1]] + x_proj
            line_y = [hist_vals[-1]] + proj_vals
        else:
            line_x = x_proj
            line_y = proj_vals

        ax.plot(line_x, line_y, color="#0D9488", linewidth=2.0, linestyle="--", marker="o", markersize=4, label="AI Forecast")

        # Reference safety stock / avg line
        if fc.avg_daily_sales > Decimal("0.00"):
            ax.axhline(float(fc.avg_daily_sales), color="#D97706", linestyle=":", linewidth=1.2, label=f"Avg Daily ({fc.avg_daily_sales})")

        ax.set_title(f"Demand Velocity & 7-Day Forward Projection ({fc.unit})", fontsize=10, fontweight="bold", color="#0F172A")
        ax.set_ylabel(f"Quantity ({fc.unit})", fontsize=8, color="#475569")
        ax.tick_params(axis="y", labelsize=8)

        step = max(1, len(all_dates) // 7)
        tick_indices = list(range(0, len(all_dates), step))
        if len(all_dates) - 1 not in tick_indices:
            tick_indices.append(len(all_dates) - 1)
        ax.set_xticks(tick_indices)
        ax.set_xticklabels([all_dates[i] for i in tick_indices], rotation=25, fontsize=7)

        ax.legend(loc="upper left", frameon=False, fontsize=8)
        ax.set_facecolor("#FFFFFF")
        ax.grid(True, linestyle="--", linewidth=0.5, color="#F1F5F9", axis="y")
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

        self.proj_fig.tight_layout()
        self.proj_canvas.draw()

    def _clear_inspector(self) -> None:
        self.insp_title.setText("No products matching filter")
        self.insp_reasoning.setText("Adjust search terms or risk filters above to display inventory forecasts.")
        self.restock_summary_lbl.setText("")
        self.approve_restock_btn.setEnabled(False)
        self.proj_fig.clear()
        self.proj_canvas.draw()
        self.proj_table.clearContents()

    def _on_approve_restock_clicked(self) -> None:
        if self._selected_forecast:
            self._prompt_human_approval_restock(self._selected_forecast)

    def _prompt_human_approval_restock(self, fc: DemandForecast) -> None:
        """Enforces mandatory human confirmation before altering stock inventory."""
        dlg = ReceiveStockDialog(
            inventory_service=self.inv_service,
            product_service=self.prod_service,
            preselected_product_id=fc.product_id,
            parent=self,
        )
        # Pre-fill suggested replenishment quantity
        if fc.suggested_reorder_qty > Decimal("0.00"):
            dlg.quantity_spin.setValue(float(fc.suggested_reorder_qty))
        dlg.reference_input.setText("AI-REORDER-ROP")
        dlg.reason_input.setText(f"AI Replenishment: Restock {fc.product_name} (ROP: {fc.reorder_point})")

        if dlg.exec() == QDialog.DialogCode.Accepted:
            # Re-run forecasts and notify system
            self.refresh_forecasts()
            self.inventory_replenished.emit()

    # ----------------------------------------------------------------------
    # Chat Assistant Execution Logic
    # ----------------------------------------------------------------------
    def _handle_user_send(self) -> None:
        query = self.chat_input.text().strip()
        if not query:
            return

        self.chat_input.clear()
        self._send_prompt(query)

    def _send_prompt(self, query: str) -> None:
        # Add user bubble
        self._append_user_message(query)

        # Formulate assistant response
        resp = self.assistant.ask(query)
        self._append_assistant_message(resp.text)

    def _append_user_message(self, message: str) -> None:
        bubble = QFrame()
        bubble.setStyleSheet("""
            QFrame {
                background: #0D9488;
                border-radius: 12px;
                border-bottom-right-radius: 2px;
                padding: 10px 14px;
            }
        """)
        b_layout = QVBoxLayout(bubble)
        b_layout.setContentsMargins(0, 0, 0, 0)
        lbl = QLabel(message)
        lbl.setStyleSheet("color: #FFFFFF; font-size: 13px; font-weight: 500;")
        lbl.setWordWrap(True)
        b_layout.addWidget(lbl)

        row_layout = QHBoxLayout()
        row_layout.addStretch()
        row_layout.addWidget(bubble)
        self.chat_layout.insertLayout(self.chat_layout.count() - 1, row_layout)
        self._scroll_chat_to_bottom()

    def _append_assistant_message(self, message: str) -> None:
        bubble = QFrame()
        bubble.setStyleSheet("""
            QFrame {
                background: #FFFFFF;
                border: 1px solid #E2E8F0;
                border-left: 3px solid #0D9488;
                border-radius: 12px;
                border-top-left-radius: 2px;
                padding: 12px 16px;
            }
        """)
        b_layout = QVBoxLayout(bubble)
        b_layout.setContentsMargins(0, 0, 0, 0)
        lbl = QLabel()
        lbl.setTextFormat(Qt.TextFormat.MarkdownText)
        lbl.setText(message)
        lbl.setStyleSheet("color: #1E293B; font-size: 12px; line-height: 1.5;")
        lbl.setWordWrap(True)
        b_layout.addWidget(lbl)

        row_layout = QHBoxLayout()
        row_layout.addWidget(bubble)
        row_layout.addStretch()
        self.chat_layout.insertLayout(self.chat_layout.count() - 1, row_layout)
        self._scroll_chat_to_bottom()

    def _scroll_chat_to_bottom(self) -> None:
        self.chat_scroll.verticalScrollBar().setValue(
            self.chat_scroll.verticalScrollBar().maximum()
        )
