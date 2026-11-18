"""Sales Reports and Business Intelligence user interface for Smart Grocery.

Provides interactive turnover trends, category contributions, product velocity rankings,
store peak-hour customer traffic analysis, payment method distributions,
Pandas-powered CSV ledger exports, and ReportLab-powered executive PDF reporting.
"""

from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
import matplotlib.ticker as ticker
from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from database.connection import DatabaseManager
from database.repository import get_setting
from reports.analytics_service import (
    SalesAnalyticsService,
    TurnoverSummary,
)
from reports.printer_service import open_pdf_in_system_viewer


class ReportsView(QWidget):
    """Primary Business Intelligence and Analytics view for retail store owners."""

    def __init__(self, db_manager: DatabaseManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.db_manager = db_manager
        self.analytics_service = SalesAnalyticsService(self.db_manager)

        self._setup_ui()
        self.refresh_analytics()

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

        # 1. Header & Filter Bar
        self._build_header(self.main_layout)

        # 2. Executive KPI Cards Strip
        self._build_kpi_strip(self.main_layout)

        # 3. Tabbed Analytics Notebook
        self._build_tabs(self.main_layout)

        scroll_area.setWidget(container)
        outer_layout.addWidget(scroll_area)

    def _build_header(self, layout: QVBoxLayout) -> None:
        """Construct page title and responsive date filtering toolbar."""
        # Row 1: Title and Export Actions
        top_row = QHBoxLayout()
        top_row.setSpacing(12)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title = QLabel("Sales Reports & Retail Analytics")
        title.setObjectName("HeaderTitle")
        subtitle = QLabel("Turnover trends, category share, product velocity, peak traffic hours, and audit exports.")
        subtitle.setObjectName("HeaderSubtitle")
        title_col.addWidget(title)
        title_col.addWidget(subtitle)
        top_row.addLayout(title_col)
        top_row.addStretch()

        self.export_csv_btn = QPushButton("📊  Export CSV")
        self.export_csv_btn.setProperty("class", "secondary-btn")
        self.export_csv_btn.clicked.connect(self._on_export_csv)
        top_row.addWidget(self.export_csv_btn)

        self.export_pdf_btn = QPushButton("📄  Executive PDF")
        self.export_pdf_btn.setProperty("class", "primary-btn")
        self.export_pdf_btn.clicked.connect(self._on_export_pdf)
        top_row.addWidget(self.export_pdf_btn)

        layout.addLayout(top_row)

        # Row 2: Filter Toolbar Card
        filter_card = QFrame()
        filter_card.setProperty("class", "section-card")
        filter_card.setStyleSheet("padding: 8px 12px; border-radius: 8px;")
        f_layout = QHBoxLayout(filter_card)
        f_layout.setContentsMargins(0, 0, 0, 0)
        f_layout.setSpacing(10)

        f_lbl = QLabel("Date Range:")
        f_lbl.setStyleSheet("font-weight: 600; color: #475569; font-size: 12px;")
        f_layout.addWidget(f_lbl)

        # Date preset selector
        self.preset_combo = QComboBox()
        self.preset_combo.addItems([
            "Last 7 Days",
            "Today",
            "Yesterday",
            "Last 30 Days",
            "This Month",
            "All Time",
            "Custom Range",
        ])
        self.preset_combo.setCurrentText("Last 7 Days")
        self.preset_combo.currentIndexChanged.connect(self._on_preset_changed)
        f_layout.addWidget(self.preset_combo)

        # Custom date pickers
        today = QDate.currentDate()
        self.start_date_edit = QDateEdit()
        self.start_date_edit.setCalendarPopup(True)
        self.start_date_edit.setDate(today.addDays(-6))
        self.start_date_edit.setEnabled(False)

        self.end_date_edit = QDateEdit()
        self.end_date_edit.setCalendarPopup(True)
        self.end_date_edit.setDate(today)
        self.end_date_edit.setEnabled(False)

        date_group = QHBoxLayout()
        date_group.setSpacing(6)
        lbl_to = QLabel("to")
        lbl_to.setStyleSheet("color: #64748B; font-weight: 500;")
        date_group.addWidget(self.start_date_edit)
        date_group.addWidget(lbl_to)
        date_group.addWidget(self.end_date_edit)
        f_layout.addLayout(date_group)

        self.refresh_btn = QPushButton("🔄  Apply")
        self.refresh_btn.setProperty("class", "secondary-btn")
        self.refresh_btn.clicked.connect(self.refresh_analytics)
        f_layout.addWidget(self.refresh_btn)

        f_layout.addStretch()
        layout.addWidget(filter_card)

    def _build_kpi_strip(self, layout: QVBoxLayout) -> None:
        """Build the top summary KPI cards strip."""
        kpi_grid = QGridLayout()
        kpi_grid.setSpacing(12)

        self.card_revenue = self._create_kpi_card("Total Net Revenue", "₹ 0.00", "Turnover after discounts", "#0D9488")
        self.card_orders = self._create_kpi_card("Total Orders", "0 Bills", "Completed checkout sales", "#0F172A")
        self.card_aov = self._create_kpi_card("Average Order Value", "₹ 0.00", "Average customer basket", "#2563EB")
        self.card_margin = self._create_kpi_card("Gross Profit Margin", "₹ 0.00 (0%)", "Margin over product cost", "#059669")
        self.card_items = self._create_kpi_card("Total Units Sold", "0 units", "Volume across all items", "#7C3AED")

        kpi_grid.addWidget(self.card_revenue, 0, 0)
        kpi_grid.addWidget(self.card_orders, 0, 1)
        kpi_grid.addWidget(self.card_aov, 0, 2)
        kpi_grid.addWidget(self.card_margin, 0, 3)
        kpi_grid.addWidget(self.card_items, 0, 4)

        layout.addLayout(kpi_grid)

    def _create_kpi_card(self, title: str, initial_value: str, subtext: str, color: str) -> QFrame:
        """Create a styled metric card container."""
        card = QFrame()
        card.setProperty("class", "metric-card")
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(14, 12, 14, 12)
        c_layout.setSpacing(4)

        title_lbl = QLabel(title.upper())
        title_lbl.setProperty("class", "card-title")
        title_lbl.setStyleSheet("color: #64748B; font-size: 10px; font-weight: 700; letter-spacing: 0.5px;")

        val_lbl = QLabel(initial_value)
        val_lbl.setProperty("class", "card-value")
        val_lbl.setStyleSheet(f"color: {color}; font-size: 20px; font-weight: 800;")
        card.value_label = val_lbl  # type: ignore[attr-defined]

        sub_lbl = QLabel(subtext)
        sub_lbl.setProperty("class", "card-subtext")
        sub_lbl.setStyleSheet("color: #94A3B8; font-size: 11px;")

        c_layout.addWidget(title_lbl)
        c_layout.addWidget(val_lbl)
        c_layout.addWidget(sub_lbl)
        return card

    def _build_tabs(self, layout: QVBoxLayout) -> None:
        """Create tabbed interface for charts, tables, and distributions."""
        self.tabs = QTabWidget()
        self.tabs.setMinimumHeight(520)

        # Tab 1: Sales & Volume Trends
        self.trend_tab = QWidget()
        self._build_trend_tab(self.trend_tab)
        self.tabs.addTab(self.trend_tab, "📈  Sales & Volume Trends")

        # Tab 2: Category Breakdown
        self.category_tab = QWidget()
        self._build_category_tab(self.category_tab)
        self.tabs.addTab(self.category_tab, "🏷️  Category Performance")

        # Tab 3: Top Selling Products
        self.products_tab = QWidget()
        self._build_products_tab(self.products_tab)
        self.tabs.addTab(self.products_tab, "🏆  Top Selling Products")

        # Tab 4: Store Peak Hours
        self.hours_tab = QWidget()
        self._build_hours_tab(self.hours_tab)
        self.tabs.addTab(self.hours_tab, "⏰  Store Peak Hours")

        # Tab 5: Payment Methods
        self.payments_tab = QWidget()
        self._build_payments_tab(self.payments_tab)
        self.tabs.addTab(self.payments_tab, "💳  Payment Methods")

        layout.addWidget(self.tabs)

    # ----------------------------------------------------------------------
    # Tab 1: Sales & Volume Trends
    # ----------------------------------------------------------------------
    def _build_trend_tab(self, tab: QWidget) -> None:
        tab_layout = QVBoxLayout(tab)
        tab_layout.setContentsMargins(16, 16, 16, 16)
        tab_layout.setSpacing(12)

        # Matplotlib Figure Canvas
        self.trend_fig = Figure(figsize=(9, 4), dpi=100)
        self.trend_fig.patch.set_facecolor("#FFFFFF")
        self.trend_canvas = FigureCanvasQTAgg(self.trend_fig)
        self.trend_canvas.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        tab_layout.addWidget(self.trend_canvas)

        # Footer statistics summary bar
        stat_bar = QHBoxLayout()
        stat_bar.setSpacing(12)

        self.stat_peak_day = QLabel("Peak Sales Day: —")
        self.stat_peak_day.setStyleSheet("background: #F1F5F9; border-radius: 6px; padding: 6px 12px; font-weight: 600; color: #0F172A;")

        self.stat_avg_day = QLabel("Avg Daily Revenue: —")
        self.stat_avg_day.setStyleSheet("background: #F1F5F9; border-radius: 6px; padding: 6px 12px; font-weight: 600; color: #0F172A;")

        self.stat_active_days = QLabel("Active Trading Days: —")
        self.stat_active_days.setStyleSheet("background: #F1F5F9; border-radius: 6px; padding: 6px 12px; font-weight: 600; color: #0F172A;")

        stat_bar.addWidget(self.stat_peak_day)
        stat_bar.addWidget(self.stat_avg_day)
        stat_bar.addWidget(self.stat_active_days)
        stat_bar.addStretch()
        tab_layout.addLayout(stat_bar)

    # ----------------------------------------------------------------------
    # Tab 2: Category Breakdown
    # ----------------------------------------------------------------------
    def _build_category_tab(self, tab: QWidget) -> None:
        tab_layout = QHBoxLayout(tab)
        tab_layout.setContentsMargins(16, 16, 16, 16)
        tab_layout.setSpacing(16)

        # Left: Donut Chart
        left_box = QWidget()
        left_layout = QVBoxLayout(left_box)
        left_layout.setContentsMargins(0, 0, 0, 0)
        self.cat_fig = Figure(figsize=(5, 4), dpi=100)
        self.cat_fig.patch.set_facecolor("#FFFFFF")
        self.cat_canvas = FigureCanvasQTAgg(self.cat_fig)
        self.cat_canvas.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        left_layout.addWidget(self.cat_canvas)

        # Right: Category Data Table
        right_box = QWidget()
        right_layout = QVBoxLayout(right_box)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(8)

        table_title = QLabel("Category Sales Breakdown")
        table_title.setStyleSheet("font-size: 13px; font-weight: 700; color: #0F172A;")
        right_layout.addWidget(table_title)

        self.cat_table = QTableWidget()
        self.cat_table.setColumnCount(5)
        self.cat_table.setHorizontalHeaderLabels([
            "Category Name",
            "Orders",
            "Units Sold",
            "Gross Revenue",
            "Store Share %",
        ])
        self.cat_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.cat_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.cat_table.setColumnWidth(1, 65)
        self.cat_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.cat_table.setColumnWidth(2, 75)
        self.cat_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.cat_table.setColumnWidth(3, 105)
        self.cat_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self.cat_table.setColumnWidth(4, 85)
        self.cat_table.verticalHeader().setVisible(False)
        self.cat_table.setAlternatingRowColors(True)
        right_layout.addWidget(self.cat_table)

        tab_layout.addWidget(left_box, 4)
        tab_layout.addWidget(right_box, 6)

    # ----------------------------------------------------------------------
    # Tab 3: Top Selling Products
    # ----------------------------------------------------------------------
    def _build_products_tab(self, tab: QWidget) -> None:
        tab_layout = QVBoxLayout(tab)
        tab_layout.setContentsMargins(16, 16, 16, 16)
        tab_layout.setSpacing(12)

        # Toolbar
        toolbar = QHBoxLayout()
        toolbar.setSpacing(10)

        sort_lbl = QLabel("Rank By:")
        sort_lbl.setStyleSheet("font-weight: 600; color: #475569;")
        self.prod_sort_combo = QComboBox()
        self.prod_sort_combo.addItems(["Highest Gross Revenue", "Units Sold Volume"])
        self.prod_sort_combo.currentIndexChanged.connect(self._refresh_products_tab)

        limit_lbl = QLabel("Limit:")
        limit_lbl.setStyleSheet("font-weight: 600; color: #475569;")
        self.prod_limit_combo = QComboBox()
        self.prod_limit_combo.addItems(["Top 10", "Top 25", "Top 50"])
        self.prod_limit_combo.currentIndexChanged.connect(self._refresh_products_tab)

        toolbar.addWidget(sort_lbl)
        toolbar.addWidget(self.prod_sort_combo)
        toolbar.addWidget(limit_lbl)
        toolbar.addWidget(self.prod_limit_combo)
        toolbar.addStretch()
        tab_layout.addLayout(toolbar)

        # Product Table
        self.prod_table = QTableWidget()
        self.prod_table.setColumnCount(8)
        self.prod_table.setHorizontalHeaderLabels([
            "Rank",
            "Product Name",
            "Category",
            "Units Sold",
            "Revenue (₹)",
            "COGS (₹)",
            "Gross Profit (₹)",
            "Margin %",
        ])
        self.prod_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.prod_table.setColumnWidth(0, 45)
        self.prod_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.prod_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.prod_table.setColumnWidth(2, 120)
        self.prod_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.prod_table.setColumnWidth(3, 75)
        self.prod_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self.prod_table.setColumnWidth(4, 90)
        self.prod_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.Fixed)
        self.prod_table.setColumnWidth(5, 85)
        self.prod_table.horizontalHeader().setSectionResizeMode(6, QHeaderView.ResizeMode.Fixed)
        self.prod_table.setColumnWidth(6, 90)
        self.prod_table.horizontalHeader().setSectionResizeMode(7, QHeaderView.ResizeMode.Fixed)
        self.prod_table.setColumnWidth(7, 75)
        self.prod_table.verticalHeader().setVisible(False)
        self.prod_table.setAlternatingRowColors(True)
        tab_layout.addWidget(self.prod_table)

    # ----------------------------------------------------------------------
    # Tab 4: Store Peak Hours
    # ----------------------------------------------------------------------
    def _build_hours_tab(self, tab: QWidget) -> None:
        tab_layout = QVBoxLayout(tab)
        tab_layout.setContentsMargins(16, 16, 16, 16)
        tab_layout.setSpacing(12)

        self.hours_fig = Figure(figsize=(9, 4), dpi=100)
        self.hours_fig.patch.set_facecolor("#FFFFFF")
        self.hours_canvas = FigureCanvasQTAgg(self.hours_fig)
        self.hours_canvas.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        tab_layout.addWidget(self.hours_canvas)

        self.hours_insight_lbl = QLabel("Busiest Store Hours: —")
        self.hours_insight_lbl.setStyleSheet(
            "background: #EFF6FF; border: 1px solid #BFDBFE; border-radius: 6px; padding: 8px 14px; font-weight: 600; color: #1E40AF;"
        )
        tab_layout.addWidget(self.hours_insight_lbl)

    # ----------------------------------------------------------------------
    # Tab 5: Payment Methods
    # ----------------------------------------------------------------------
    def _build_payments_tab(self, tab: QWidget) -> None:
        tab_layout = QHBoxLayout(tab)
        tab_layout.setContentsMargins(16, 16, 16, 16)
        tab_layout.setSpacing(16)

        # Left: Donut Chart
        left_box = QWidget()
        left_layout = QVBoxLayout(left_box)
        left_layout.setContentsMargins(0, 0, 0, 0)
        self.pay_fig = Figure(figsize=(5, 4), dpi=100)
        self.pay_fig.patch.set_facecolor("#FFFFFF")
        self.pay_canvas = FigureCanvasQTAgg(self.pay_fig)
        self.pay_canvas.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        left_layout.addWidget(self.pay_canvas)

        # Right: Payment Data Table
        right_box = QWidget()
        right_layout = QVBoxLayout(right_box)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(8)

        table_title = QLabel("Tender Method Breakdown")
        table_title.setStyleSheet("font-size: 13px; font-weight: 700; color: #0F172A;")
        right_layout.addWidget(table_title)

        self.pay_table = QTableWidget()
        self.pay_table.setColumnCount(4)
        self.pay_table.setHorizontalHeaderLabels([
            "Payment Method",
            "Transactions",
            "Total Amount (₹)",
            "Share %",
        ])
        self.pay_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.pay_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.pay_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.pay_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.pay_table.verticalHeader().setVisible(False)
        self.pay_table.setAlternatingRowColors(True)
        right_layout.addWidget(self.pay_table)

        tab_layout.addWidget(left_box, 4)
        tab_layout.addWidget(right_box, 6)

    # ----------------------------------------------------------------------
    # Event Handlers & Controller Logic
    # ----------------------------------------------------------------------
    def _on_preset_changed(self, index: int) -> None:
        """Update start/end dates when user picks a preset."""
        preset_text = self.preset_combo.currentText()
        if preset_text == "Custom Range":
            self.start_date_edit.setEnabled(True)
            self.end_date_edit.setEnabled(True)
            return

        self.start_date_edit.setEnabled(False)
        self.end_date_edit.setEnabled(False)

        preset_key = preset_text.lower().replace(" ", "_")
        s_str, e_str = SalesAnalyticsService.get_date_range_bounds(preset_key)
        self.start_date_edit.setDate(QDate.fromString(s_str, "yyyy-MM-dd"))
        self.end_date_edit.setDate(QDate.fromString(e_str, "yyyy-MM-dd"))
        self.refresh_analytics()

    def _get_active_date_range(self) -> tuple[str, str]:
        """Fetch current date range from inputs."""
        s_date = self.start_date_edit.date().toString("yyyy-MM-dd")
        e_date = self.end_date_edit.date().toString("yyyy-MM-dd")
        return s_date, e_date

    def refresh_analytics(self) -> None:
        """Full re-calculation of all business intelligence metrics and charts."""
        start_date, end_date = self._get_active_date_range()

        with self.db_manager.read_only() as conn:
            currency = get_setting(conn, "currency_symbol", "₹")

        # 1. Update KPI Cards Strip
        summary = self.analytics_service.get_turnover_summary(start_date, end_date)
        self.card_revenue.value_label.setText(f"{currency} {summary.net_revenue:,.2f}")  # type: ignore[attr-defined]
        self.card_orders.value_label.setText(f"{summary.total_orders} Bills")  # type: ignore[attr-defined]
        self.card_aov.value_label.setText(f"{currency} {summary.average_order_value:,.2f}")  # type: ignore[attr-defined]
        self.card_margin.value_label.setText(f"{currency} {summary.gross_profit:,.2f} ({summary.gross_profit_margin_pct}%)")  # type: ignore[attr-defined]
        self.card_items.value_label.setText(f"{summary.total_items_sold:,.2f} units")  # type: ignore[attr-defined]

        # 2. Render Tab 1: Sales Trend Chart
        self._render_trend_chart(start_date, end_date, currency)

        # 3. Render Tab 2: Category Breakdown
        self._render_category_tab(start_date, end_date, currency)

        # 4. Render Tab 3: Top Selling Products
        self._refresh_products_tab()

        # 5. Render Tab 4: Peak Hours
        self._render_hours_chart(start_date, end_date)

        # 6. Render Tab 5: Payment Methods
        self._render_payments_tab(start_date, end_date, currency)

    def _render_trend_chart(self, start_date: str, end_date: str, currency: str) -> None:
        """Render dual-axis daily revenue line and transaction count bar chart."""
        trend_data = self.analytics_service.get_daily_sales_trend(start_date, end_date)

        self.trend_fig.clear()
        ax1 = self.trend_fig.add_subplot(111)

        dates = [p.date_str[5:] for p in trend_data]  # "MM-DD"
        revenues = [float(p.revenue) for p in trend_data]
        orders = [p.orders_count for p in trend_data]

        if not trend_data or all(r == 0 for r in revenues):
            ax1.text(0.5, 0.5, "No sales recorded for this period", horizontalalignment="center", verticalalignment="center", transform=ax1.transAxes, color="#94A3B8", fontsize=12)
            ax1.set_axis_off()
            self.trend_canvas.draw()
            self.stat_peak_day.setText("Peak Sales Day: —")
            self.stat_avg_day.setText("Avg Daily Revenue: —")
            self.stat_active_days.setText("Active Trading Days: 0")
            return

        # Secondary Y-Axis for orders
        ax2 = ax1.twinx()

        # Orders Bar
        bars = ax2.bar(dates, orders, color="#E2E8F0", width=0.4, alpha=0.7, label="Transactions")
        ax2.set_ylabel("Order Count", color="#64748B", fontsize=9)
        ax2.yaxis.set_major_locator(ticker.MaxNLocator(integer=True))
        ax2.tick_params(axis="y", labelcolor="#64748B", labelsize=8)
        ax2.grid(False)

        # Revenue Line
        line = ax1.plot(dates, revenues, color="#0D9488", linewidth=2.5, marker="o", markersize=5, label="Revenue")
        ax1.fill_between(dates, revenues, color="#CCFBF1", alpha=0.35)
        ax1.set_ylabel(f"Turnover ({currency})", color="#0D9488", fontsize=9, fontweight="bold")
        ax1.tick_params(axis="y", labelcolor="#0D9488", labelsize=8)
        ax1.tick_params(axis="x", labelcolor="#475569", labelsize=8, rotation=35 if len(dates) > 10 else 0)

        # Background and grid
        ax1.set_facecolor("#FFFFFF")
        ax1.grid(True, linestyle="--", linewidth=0.5, color="#F1F5F9", alpha=0.8)
        ax1.spines["top"].set_visible(False)
        ax2.spines["top"].set_visible(False)

        # Combine legends
        lines, labels = ax1.get_legend_handles_labels()
        lines2, labels2 = ax2.get_legend_handles_labels()
        ax1.legend(lines + lines2, labels + labels2, loc="upper left", frameon=False, fontsize=8)

        self.trend_fig.tight_layout()
        self.trend_canvas.draw()

        # Calculate highlight statistics
        max_rev = max(revenues) if revenues else 0.0
        max_idx = revenues.index(max_rev) if revenues else -1
        peak_str = f"{trend_data[max_idx].date_str} ({currency} {max_rev:,.2f})" if max_idx >= 0 and max_rev > 0 else "—"
        avg_rev = sum(revenues) / len(revenues) if revenues else 0.0
        active_days = sum(1 for o in orders if o > 0)

        self.stat_peak_day.setText(f"Peak Sales Day: {peak_str}")
        self.stat_avg_day.setText(f"Avg Daily Revenue: {currency} {avg_rev:,.2f}")
        self.stat_active_days.setText(f"Active Trading Days: {active_days} of {len(trend_data)}")

    def _render_category_tab(self, start_date: str, end_date: str, currency: str) -> None:
        """Render donut chart and populate category table."""
        categories = self.analytics_service.get_category_distribution(start_date, end_date)

        # 1. Update Donut Chart
        self.cat_fig.clear()
        ax = self.cat_fig.add_subplot(111)

        palette = ["#0D9488", "#38BDF8", "#F59E0B", "#6366F1", "#EC4899", "#10B981", "#8B5CF6", "#F97316"]

        if not categories or all(c.total_revenue == Decimal("0.00") for c in categories):
            ax.text(0.5, 0.5, "No category sales recorded", horizontalalignment="center", verticalalignment="center", transform=ax.transAxes, color="#94A3B8")
            ax.set_axis_off()
        else:
            labels = [c.category_name for c in categories]
            values = [float(c.total_revenue) for c in categories]
            colors_list = [palette[i % len(palette)] for i in range(len(labels))]

            wedges, texts, autotexts = ax.pie(
                values,
                labels=labels if len(labels) <= 5 else None,
                autopct="%1.1f%%",
                startangle=140,
                colors=colors_list,
                wedgeprops={"width": 0.45, "edgecolor": "#FFFFFF", "linewidth": 1.5},
                pctdistance=0.75,
            )
            for autotext in autotexts:
                autotext.set_color("#FFFFFF")
                autotext.set_fontsize(8)
                autotext.set_weight("bold")
            for text in texts:
                text.set_fontsize(8)
                text.set_color("#334155")

            if len(labels) > 5:
                ax.legend(wedges, labels, loc="center left", bbox_to_anchor=(1, 0, 0.5, 1), fontsize=7, frameon=False)

        self.cat_fig.tight_layout()
        self.cat_canvas.draw()

        # 2. Update Table
        self.cat_table.setRowCount(len(categories))
        for row, c in enumerate(categories):
            self.cat_table.setItem(row, 0, QTableWidgetItem(c.category_name))
            self.cat_table.setItem(row, 1, QTableWidgetItem(str(c.orders_count)))
            self.cat_table.setItem(row, 2, QTableWidgetItem(f"{c.items_sold:,.2f}"))
            self.cat_table.setItem(row, 3, QTableWidgetItem(f"{currency} {c.total_revenue:,.2f}"))
            self.cat_table.setItem(row, 4, QTableWidgetItem(f"{c.share_pct}%"))

    def _refresh_products_tab(self) -> None:
        """Update top-selling products table according to selected sort and limit."""
        start_date, end_date = self._get_active_date_range()
        sort_by = "revenue" if self.prod_sort_combo.currentIndex() == 0 else "volume"
        limit = int(self.prod_limit_combo.currentText().replace("Top ", ""))

        with self.db_manager.read_only() as conn:
            currency = get_setting(conn, "currency_symbol", "₹")

        products = self.analytics_service.get_top_selling_products(
            start_date, end_date, limit=limit, sort_by=sort_by
        )

        self.prod_table.setRowCount(len(products))
        for idx, p in enumerate(products, start=1):
            rank_item = QTableWidgetItem(f"#{idx}")
            rank_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.prod_table.setItem(idx - 1, 0, rank_item)

            name_item = QTableWidgetItem(p.product_name)
            name_item.setFont(name_item.font())
            self.prod_table.setItem(idx - 1, 1, name_item)

            self.prod_table.setItem(idx - 1, 2, QTableWidgetItem(p.category_name))
            self.prod_table.setItem(idx - 1, 3, QTableWidgetItem(f"{p.quantity_sold:,.2f} {p.unit}"))
            self.prod_table.setItem(idx - 1, 4, QTableWidgetItem(f"{currency} {p.gross_revenue:,.2f}"))
            self.prod_table.setItem(idx - 1, 5, QTableWidgetItem(f"{currency} {p.cost_of_goods:,.2f}"))

            profit_item = QTableWidgetItem(f"{currency} {p.gross_profit:,.2f}")
            if p.gross_profit > Decimal("0.00"):
                profit_item.setForeground(Qt.GlobalColor.darkGreen)
            self.prod_table.setItem(idx - 1, 6, profit_item)

            margin_item = QTableWidgetItem(f"{p.margin_pct}%")
            if p.margin_pct >= Decimal("20.0"):
                margin_item.setForeground(Qt.GlobalColor.darkGreen)
            elif p.margin_pct >= Decimal("10.0"):
                margin_item.setForeground(Qt.GlobalColor.darkYellow)
            self.prod_table.setItem(idx - 1, 7, margin_item)

    def _render_hours_chart(self, start_date: str, end_date: str) -> None:
        """Render customer shopping rush hours histogram."""
        hours_data = self.analytics_service.get_hourly_distribution(start_date, end_date)

        self.hours_fig.clear()
        ax = self.hours_fig.add_subplot(111)

        # Retail store focus: show hours from 7 AM to 11 PM (7 to 23)
        retail_hours = [h for h in hours_data if 7 <= h.hour <= 23]
        labels = [h.label for h in retail_hours]
        orders = [h.orders_count for h in retail_hours]
        revenues = [float(h.total_revenue) for h in retail_hours]

        if not retail_hours or all(o == 0 for o in orders):
            ax.text(0.5, 0.5, "No hourly traffic recorded in this period", horizontalalignment="center", verticalalignment="center", transform=ax.transAxes, color="#94A3B8")
            ax.set_axis_off()
            self.hours_canvas.draw()
            self.hours_insight_lbl.setText("Busiest Store Hours: No customer footfall data available yet.")
            return

        bars = ax.bar(labels, orders, color="#38BDF8", edgecolor="#0284C7", linewidth=1.0, alpha=0.85)

        # Highlight max hour
        max_orders = max(orders)
        if max_orders > 0:
            max_idx = orders.index(max_orders)
            bars[max_idx].set_color("#0D9488")
            bars[max_idx].set_edgecolor("#0F766E")

            busiest = retail_hours[max_idx]
            self.hours_insight_lbl.setText(
                f"🔥 Peak Customer Rush: {busiest.label} with {busiest.orders_count} transactions and ₹ {busiest.total_revenue:,.2f} turnover."
            )
        else:
            self.hours_insight_lbl.setText("Busiest Store Hours: No peak traffic detected.")

        ax.set_ylabel("Transactions Count", color="#475569", fontsize=9, fontweight="bold")
        ax.tick_params(axis="x", labelsize=8, rotation=45)
        ax.tick_params(axis="y", labelsize=8)
        ax.yaxis.set_major_locator(ticker.MaxNLocator(integer=True))
        ax.set_facecolor("#FFFFFF")
        ax.grid(True, linestyle="--", linewidth=0.5, color="#F1F5F9", axis="y")
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

        self.hours_fig.tight_layout()
        self.hours_canvas.draw()

    def _render_payments_tab(self, start_date: str, end_date: str, currency: str) -> None:
        """Render tender methods breakdown table and donut chart."""
        payments = self.analytics_service.get_payment_method_breakdown(start_date, end_date)

        # 1. Donut Chart
        self.pay_fig.clear()
        ax = self.pay_fig.add_subplot(111)

        palette = ["#10B981", "#3B82F6", "#8B5CF6", "#F59E0B"]

        if not payments or all(p.total_amount == Decimal("0.00") for p in payments):
            ax.text(0.5, 0.5, "No payment records found", horizontalalignment="center", verticalalignment="center", transform=ax.transAxes, color="#94A3B8")
            ax.set_axis_off()
        else:
            labels = [p.payment_method for p in payments]
            values = [float(p.total_amount) for p in payments]
            colors_list = [palette[i % len(palette)] for i in range(len(labels))]

            wedges, texts, autotexts = ax.pie(
                values,
                labels=labels,
                autopct="%1.1f%%",
                startangle=90,
                colors=colors_list,
                wedgeprops={"width": 0.45, "edgecolor": "#FFFFFF", "linewidth": 1.5},
                pctdistance=0.75,
            )
            for autotext in autotexts:
                autotext.set_color("#FFFFFF")
                autotext.set_fontsize(8)
                autotext.set_weight("bold")
            for text in texts:
                text.set_fontsize(8)
                text.set_color("#334155")

        self.pay_fig.tight_layout()
        self.pay_canvas.draw()

        # 2. Table
        self.pay_table.setRowCount(len(payments))
        for row, p in enumerate(payments):
            self.pay_table.setItem(row, 0, QTableWidgetItem(p.payment_method))
            self.pay_table.setItem(row, 1, QTableWidgetItem(str(p.orders_count)))
            self.pay_table.setItem(row, 2, QTableWidgetItem(f"{currency} {p.total_amount:,.2f}"))
            self.pay_table.setItem(row, 3, QTableWidgetItem(f"{p.percentage}%"))

    # ----------------------------------------------------------------------
    # Export Actions
    # ----------------------------------------------------------------------
    def _on_export_csv(self) -> None:
        """Handle CSV export action."""
        start_date, end_date = self._get_active_date_range()
        clean_start = start_date.replace("-", "")
        clean_end = end_date.replace("-", "")
        suggested_name = f"Sales_Ledger_{clean_start}_{clean_end}.csv"

        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Sales Ledger to CSV",
            str(self.analytics_service.reports_dir / suggested_name),
            "CSV Spreadsheet (*.csv)",
        )
        if not file_path:
            return

        try:
            exported = self.analytics_service.export_sales_ledger_csv(start_date, end_date, file_path)
            QMessageBox.information(
                self,
                "CSV Export Complete",
                f"Sales transaction ledger was successfully exported to:\n\n{exported}",
            )
        except Exception as exc:
            QMessageBox.critical(self, "Export Error", f"Failed to export CSV ledger:\n{exc}")

    def _on_export_pdf(self) -> None:
        """Handle executive PDF report export action."""
        start_date, end_date = self._get_active_date_range()
        clean_start = start_date.replace("-", "")
        clean_end = end_date.replace("-", "")
        suggested_name = f"Executive_Analytics_Report_{clean_start}_{clean_end}.pdf"

        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Executive Analytics Report",
            str(self.analytics_service.reports_dir / suggested_name),
            "PDF Document (*.pdf)",
        )
        if not file_path:
            return

        try:
            exported = self.analytics_service.export_summary_pdf(start_date, end_date, file_path)
            reply = QMessageBox.question(
                self,
                "Report Generated",
                f"Executive Analytics Report generated successfully!\n\nWould you like to open it now?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if reply == QMessageBox.StandardButton.Yes:
                open_pdf_in_system_viewer(exported)
        except Exception as exc:
            QMessageBox.critical(self, "PDF Generation Error", f"Failed to generate analytics report:\n{exc}")
