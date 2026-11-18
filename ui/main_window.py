"""Main application window for Smart Grocery.

Implements the primary desktop shell, responsive sidebar navigation,
live SQLite-connected dashboard metrics, status bar, and placeholder views
for upcoming development milestones.
"""

from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QStatusBar,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
import matplotlib.ticker as ticker

from barcode.scanner_handler import BarcodeScannerListener
from database.connection import DatabaseManager
from database.repository import (
    get_dashboard_daily_trend,
    get_dashboard_stats,
    get_recent_sales,
    get_setting,
)
from modules.billing_service import BillingService
from modules.inventory_service import InventoryService
from modules.product_service import ProductService
from ui.ai_view import AIForecastingView
from ui.inventory_view import InventoryView
from ui.login_dialog import LoginDialog
from ui.pos_view import PosView
from ui.products_view import ProductsView
from ui.reports_view import ReportsView
from ui.sales_view import SalesView
from ui.settings_view import SettingsView
from ui.styles import APP_STYLESHEET


class MetricCard(QFrame):
    """Reusable metric summary card for the dashboard."""

    def __init__(
        self,
        icon: str,
        title: str,
        value: str,
        subtext: str,
        badge_text: str = "LIVE SQLITE",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setProperty("class", "metric-card")
        self.setMinimumWidth(220)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(6)

        # Header row: Icon, Title, and Badge
        header_layout = QHBoxLayout()
        header_layout.setSpacing(8)

        icon_label = QLabel(icon)
        icon_label.setStyleSheet("font-size: 18px;")

        title_label = QLabel(title)
        title_label.setProperty("class", "card-title")

        self.badge_label = QLabel(badge_text)
        self.badge_label.setProperty("class", "card-demo-badge")

        header_layout.addWidget(icon_label)
        header_layout.addWidget(title_label)
        header_layout.addStretch()
        header_layout.addWidget(self.badge_label)
        layout.addLayout(header_layout)

        # Main Metric Value
        self.value_label = QLabel(value)
        self.value_label.setProperty("class", "card-value")
        layout.addWidget(self.value_label)

        # Descriptive Subtext
        self.subtext_label = QLabel(subtext)
        self.subtext_label.setProperty("class", "card-subtext")
        layout.addWidget(self.subtext_label)

    def update_data(self, value: str, subtext: str, badge_text: str = "LIVE SQLITE") -> None:
        """Dynamically update card metrics."""
        self.value_label.setText(value)
        self.subtext_label.setText(subtext)
        self.badge_label.setText(badge_text)


class ModulePlaceholderWidget(QWidget):
    """Clean, informative placeholder view for unfinished modules."""

    def __init__(
        self,
        icon: str,
        title: str,
        milestone: str,
        description: str,
        capabilities: list[str],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        scroll_area = QScrollArea(self)
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(36, 36, 36, 36)
        layout.setSpacing(20)

        card = QFrame()
        card.setObjectName("PlaceholderView")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(32, 28, 32, 28)
        card_layout.setSpacing(16)

        # Icon & Title Header
        header_row = QHBoxLayout()
        header_row.setSpacing(12)

        icon_lbl = QLabel(icon)
        icon_lbl.setStyleSheet("font-size: 32px;")

        title_col = QVBoxLayout()
        title_col.setSpacing(4)
        title_lbl = QLabel(title)
        title_lbl.setObjectName("PlaceholderTitle")

        milestone_lbl = QLabel(milestone)
        milestone_lbl.setObjectName("PlaceholderMilestoneTag")

        title_col.addWidget(title_lbl)
        header_row.addLayout(title_col)
        header_row.addStretch()
        header_row.addWidget(milestone_lbl)
        card_layout.addLayout(header_row)

        # Divider line
        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setStyleSheet("color: #E2E8F0; margin: 4px 0;")
        card_layout.addWidget(divider)

        # Module Description
        desc_lbl = QLabel(description)
        desc_lbl.setObjectName("PlaceholderDesc")
        desc_lbl.setWordWrap(True)
        card_layout.addWidget(desc_lbl)

        # Planned Capabilities Header
        caps_header = QLabel("Planned Core Capabilities:")
        caps_header.setStyleSheet("font-weight: 700; color: #0F172A; font-size: 13px; margin-top: 8px;")
        card_layout.addWidget(caps_header)

        # Capability Items
        for cap in capabilities:
            cap_row = QHBoxLayout()
            cap_row.setSpacing(8)
            dot = QLabel("•")
            dot.setStyleSheet("color: #0D9488; font-weight: bold; font-size: 15px;")
            dot.setFixedWidth(12)
            cap_text = QLabel(cap)
            cap_text.setStyleSheet("color: #334155; font-size: 13px;")
            cap_row.addWidget(dot)
            cap_row.addWidget(cap_text)
            cap_row.addStretch()
            card_layout.addLayout(cap_row)

        # Status note
        note_frame = QFrame()
        note_frame.setStyleSheet(
            "background-color: #F8FAFC; border: 1px dashed #CBD5E1; border-radius: 6px; padding: 12px;"
        )
        note_layout = QHBoxLayout(note_frame)
        note_lbl = QLabel(
            "🔒 This module will be fully integrated with business logic and database persistence in its scheduled milestone."
        )
        note_lbl.setStyleSheet("color: #64748B; font-size: 12px; font-style: italic;")
        note_layout.addWidget(note_lbl)
        card_layout.addWidget(note_frame)

        layout.addWidget(card)
        layout.addStretch()

        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        scroll_area.setWidget(container)
        outer_layout.addWidget(scroll_area)


class DashboardView(QWidget):
    """Initial Dashboard page displaying live sales, retail metrics, trends, and recent orders."""

    def __init__(self, db_manager: DatabaseManager | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.db_manager = db_manager

        scroll_area = QScrollArea(self)
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)

        container = QWidget()
        container.setObjectName("ContentArea")
        main_layout = QVBoxLayout(container)
        main_layout.setContentsMargins(20, 16, 20, 20)
        main_layout.setSpacing(14)

        # 1. Welcome & Status Header
        header_row = QHBoxLayout()
        header_row.setSpacing(14)

        title_col = QVBoxLayout()
        title_col.setSpacing(4)
        welcome_title = QLabel("Dashboard & Sales Overview")
        welcome_title.setObjectName("HeaderTitle")

        subtitle = QLabel("Live sales performance, retail metrics, and recent checkout transactions.")
        subtitle.setObjectName("HeaderSubtitle")
        title_col.addWidget(welcome_title)
        title_col.addWidget(subtitle)

        header_row.addLayout(title_col)
        header_row.addStretch()

        offline_badge = QLabel("🟢 System Ready • Offline Mode")
        offline_badge.setObjectName("OfflinePill")
        header_row.addWidget(offline_badge)

        main_layout.addLayout(header_row)

        # 2. Four Periodic Sales & Metric Cards Grid
        metrics_grid = QGridLayout()
        metrics_grid.setSpacing(14)

        self.card_products = MetricCard(
            icon="🏷️",
            title="Total Products",
            value="0",
            subtext="Across catalog categories",
            badge_text="CATALOG",
        )
        self.card_sales = MetricCard(
            icon="💰",
            title="Today's Sales",
            value="₹ 0.00",
            subtext="0 transactions completed today",
            badge_text="TODAY",
        )
        self.card_low_stock = MetricCard(
            icon="⚠️",
            title="Low Stock Alerts",
            value="0 Items",
            subtext="Stock at or below threshold",
            badge_text="ALERTS",
        )
        self.card_transactions = MetricCard(
            icon="🧾",
            title="Total Transactions",
            value="0 Bills",
            subtext="Today's completed checkout sales",
            badge_text="BILLS",
        )

        metrics_grid.addWidget(self.card_products, 0, 0)
        metrics_grid.addWidget(self.card_sales, 0, 1)
        metrics_grid.addWidget(self.card_low_stock, 1, 0)
        metrics_grid.addWidget(self.card_transactions, 1, 1)

        main_layout.addLayout(metrics_grid)

        # 3. 7-Day Sales & Turnover Trend Section
        trend_frame = QFrame()
        trend_frame.setProperty("class", "section-card")
        trend_layout = QVBoxLayout(trend_frame)
        trend_layout.setContentsMargins(18, 16, 18, 16)
        trend_layout.setSpacing(10)

        trend_hdr = QHBoxLayout()
        trend_title = QLabel("7-Day Sales & Turnover Trend")
        trend_title.setProperty("class", "section-heading")
        trend_hdr.addWidget(trend_title)
        trend_hdr.addStretch()

        self.trend_summary_lbl = QLabel("Daily revenue & order volume")
        self.trend_summary_lbl.setStyleSheet("color: #64748B; font-size: 12px; font-weight: 500;")
        trend_hdr.addWidget(self.trend_summary_lbl)
        trend_layout.addLayout(trend_hdr)

        # Embedded Matplotlib Figure
        self.trend_fig = Figure(figsize=(8, 2.6), dpi=100)
        self.trend_fig.patch.set_facecolor("#FFFFFF")
        self.trend_canvas = FigureCanvasQTAgg(self.trend_fig)
        self.trend_canvas.setFixedHeight(220)
        self.trend_canvas.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        trend_layout.addWidget(self.trend_canvas)

        main_layout.addWidget(trend_frame)

        # 4. Recent Completed Transactions Table
        recent_frame = QFrame()
        recent_frame.setProperty("class", "section-card")
        recent_layout = QVBoxLayout(recent_frame)
        recent_layout.setContentsMargins(18, 16, 18, 16)
        recent_layout.setSpacing(12)

        recent_hdr = QHBoxLayout()
        recent_title = QLabel("Recent Sales Transactions")
        recent_title.setProperty("class", "section-heading")
        recent_hdr.addWidget(recent_title)
        recent_hdr.addStretch()

        self.recent_count_lbl = QLabel("Showing latest transactions")
        self.recent_count_lbl.setStyleSheet("color: #64748B; font-size: 12px; font-weight: 500;")
        recent_hdr.addWidget(self.recent_count_lbl)
        recent_layout.addLayout(recent_hdr)

        self.recent_table = QTableWidget()
        self.recent_table.setColumnCount(6)
        self.recent_table.setHorizontalHeaderLabels([
            "Invoice #",
            "Date & Time",
            "Customer",
            "Items",
            "Payment Method",
            "Total Amount",
        ])
        recent_header = self.recent_table.horizontalHeader()
        recent_header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        recent_header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        recent_header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        recent_header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        recent_header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        recent_header.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        self.recent_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.recent_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.recent_table.setAlternatingRowColors(True)
        self.recent_table.setFixedHeight(220)
        recent_layout.addWidget(self.recent_table)

        main_layout.addWidget(recent_frame)

        scroll_area.setWidget(container)
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.addWidget(scroll_area)

        # Populate with live statistics
        self.refresh_stats()

    def refresh_stats(self) -> None:
        """Fetch live statistics from the SQLite database and update summary cards, charts, and tables."""
        if not self.db_manager:
            return

        try:
            with self.db_manager.read_only() as conn:
                stats = get_dashboard_stats(conn)
                currency = stats.get("currency_symbol", "₹")

                self.card_products.update_data(
                    value=f"{stats['active_products']:,}",
                    subtext=f"Across {stats['active_categories']} categories in catalog",
                    badge_text="CATALOG",
                )
                self.card_sales.update_data(
                    value=f"{currency} {stats['today_sales_total']:,.2f}",
                    subtext=f"{stats['today_transactions']} transactions completed today",
                    badge_text="TODAY",
                )
                self.card_low_stock.update_data(
                    value=f"{stats['low_stock_count']} Items",
                    subtext="Stock at or below minimum threshold",
                    badge_text="ALERTS",
                )
                self.card_transactions.update_data(
                    value=f"{stats['today_transactions']} Bills",
                    subtext="Gross count of completed checkout sales",
                    badge_text="BILLS",
                )

                # Render 7-day sales trend chart
                trend_data = get_dashboard_daily_trend(conn, days=7)
                self._render_trend_chart(trend_data, currency)

                # Populate recent sales table
                recent_sales = get_recent_sales(conn, limit=8)
                self._populate_recent_sales(recent_sales, currency)

        except Exception as exc:
            pass

    def _render_trend_chart(self, trend_data: list[dict[str, Any]], currency: str) -> None:
        """Draw 7-day sales revenue and volume bars."""
        self.trend_fig.clear()
        ax = self.trend_fig.add_subplot(111)

        labels = [d["label"] for d in trend_data]
        revenues = [float(d["revenue"]) for d in trend_data]
        orders = [d["orders"] for d in trend_data]

        x = list(range(len(labels)))

        # Revenue bars
        ax.bar(x, revenues, color="#0D9488", alpha=0.85, width=0.45, label=f"Turnover ({currency})")
        ax.set_ylabel(f"Sales ({currency})", color="#0F172A", fontsize=9, fontweight="bold")
        ax.tick_params(axis="y", labelcolor="#0F172A", labelsize=8)
        ax.set_xticks(x)
        ax.set_xticklabels(labels, fontsize=8, color="#475569")
        ax.grid(axis="y", linestyle="--", alpha=0.3)

        # Order count line
        ax2 = ax.twinx()
        ax2.plot(x, orders, color="#D97706", marker="o", linewidth=1.8, markersize=4, label="Orders")
        ax2.set_ylabel("Bills", color="#D97706", fontsize=9, fontweight="bold")
        ax2.tick_params(axis="y", labelcolor="#D97706", labelsize=8)
        ax2.yaxis.set_major_locator(ticker.MaxNLocator(integer=True))

        total_rev = sum(revenues)
        total_orders = sum(orders)
        self.trend_summary_lbl.setText(f"Last 7 Days: {currency} {total_rev:,.2f} ({total_orders} orders)")

        self.trend_fig.tight_layout()
        self.trend_canvas.draw()

    def _populate_recent_sales(self, recent_sales: list[dict[str, Any]], currency: str) -> None:
        """Populate the recent transactions table."""
        self.recent_table.setRowCount(len(recent_sales))
        if not recent_sales:
            self.recent_count_lbl.setText("No sales transactions recorded yet.")
            return

        self.recent_count_lbl.setText(f"Showing latest {len(recent_sales)} transactions")
        for row, sale in enumerate(recent_sales):
            inv_item = QTableWidgetItem(sale["invoice_number"])
            inv_item.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

            time_item = QTableWidgetItem(sale["created_at"])
            time_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            cust_item = QTableWidgetItem(sale["customer_name"])

            items_item = QTableWidgetItem(f"{sale['item_count']} items")
            items_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            pm_item = QTableWidgetItem(sale["payment_method"].upper())
            pm_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            amt_item = QTableWidgetItem(f"{currency} {sale['total_amount']:,.2f}")
            amt_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            self.recent_table.setItem(row, 0, inv_item)
            self.recent_table.setItem(row, 1, time_item)
            self.recent_table.setItem(row, 2, cust_item)
            self.recent_table.setItem(row, 3, items_item)
            self.recent_table.setItem(row, 4, pm_item)
            self.recent_table.setItem(row, 5, amt_item)


class MainWindow(QMainWindow):
    """Main desktop application window for Smart Grocery."""

    def __init__(self, db_manager: DatabaseManager | None = None) -> None:
        super().__init__()
        self.db_manager = db_manager or DatabaseManager()
        self.product_service = ProductService(self.db_manager)
        self.inventory_service = InventoryService(self.db_manager)
        self.billing_service = BillingService(self.db_manager)

        self.setWindowTitle("Smart Grocery — Retail & POS Management")
        self.setMinimumSize(1000, 650)
        self.resize(1200, 750)

        # Apply global application stylesheet
        self.setStyleSheet(APP_STYLESHEET)

        # Setup Central Layout and UI Components
        self._setup_ui()
        self._setup_status_bar()

        # Setup global USB barcode scanner listener (HID hardware event filter)
        self.scanner_listener = BarcodeScannerListener(parent=self)
        self.installEventFilter(self.scanner_listener)
        self.scanner_listener.barcode_scanned.connect(self._on_global_barcode_scanned)

    def _setup_ui(self) -> None:
        central_widget = QWidget(self)
        self.setCentralWidget(central_widget)

        root_layout = QHBoxLayout(central_widget)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 1. Left Sidebar Navigation
        sidebar = self._create_sidebar()
        root_layout.addWidget(sidebar)

        # 2. Main Stacked Widget
        self.stacked_widget = QStackedWidget(self)
        self.stacked_widget.setObjectName("ContentArea")

        # Page 0: Dashboard (connected with DatabaseManager)
        self.dashboard_view = DashboardView(db_manager=self.db_manager, parent=self)
        self.stacked_widget.addWidget(self.dashboard_view)

        # Page 1: Products & Categories (Live Service & Catalog View)
        self.products_view = ProductsView(self.product_service, parent=self)
        self.products_view.catalog_changed.connect(self.dashboard_view.refresh_stats)
        self.stacked_widget.addWidget(self.products_view)

        # Page 2: Inventory & Stock Management (Live Service & Stock View)
        self.inventory_view = InventoryView(self.inventory_service, self.product_service, parent=self)
        self.inventory_view.inventory_changed.connect(self.dashboard_view.refresh_stats)
        self.inventory_view.inventory_changed.connect(self.products_view.refresh_catalog)
        self.products_view.catalog_changed.connect(self.inventory_view.refresh_inventory)
        self.stacked_widget.addWidget(self.inventory_view)

        # Page 3: Point of Sale (POS) Billing (Live Engine & Checkout View)
        self.pos_view = PosView(self.billing_service, self.product_service, parent=self)
        self.pos_view.sale_completed.connect(self.dashboard_view.refresh_stats)
        self.pos_view.sale_completed.connect(self.inventory_view.refresh_inventory)
        self.pos_view.sale_completed.connect(self.products_view.refresh_catalog)
        self.products_view.catalog_changed.connect(self.pos_view.reload_catalog)
        self.inventory_view.inventory_changed.connect(self.pos_view.reload_catalog)
        self.stacked_widget.addWidget(self.pos_view)

        # Page 4: Sales & Invoices (Live Ledger & Invoice Generator)
        self.sales_view = SalesView(self.db_manager, parent=self)
        self.pos_view.sale_completed.connect(self.sales_view.refresh_sales)
        self.stacked_widget.addWidget(self.sales_view)

        # Page 5: Reports & Analytics (Live BI & Analytics Engine)
        self.reports_view = ReportsView(self.db_manager, parent=self)
        self.pos_view.sale_completed.connect(self.reports_view.refresh_analytics)
        self.stacked_widget.addWidget(self.reports_view)

        # Page 6: AI Demand Forecasting & Assistant (Live ML & Offline Advisor)
        self.ai_view = AIForecastingView(
            self.db_manager, self.product_service, self.inventory_service, parent=self
        )
        self.pos_view.sale_completed.connect(self.ai_view.refresh_forecasts)
        self.inventory_view.inventory_changed.connect(self.ai_view.refresh_forecasts)
        self.products_view.catalog_changed.connect(self.ai_view.refresh_forecasts)

        # Signal when owner approves replenishment from AI tab
        self.ai_view.inventory_replenished.connect(self.dashboard_view.refresh_stats)
        self.ai_view.inventory_replenished.connect(self.inventory_view.refresh_inventory)
        self.ai_view.inventory_replenished.connect(self.products_view.refresh_catalog)
        self.ai_view.inventory_replenished.connect(self.pos_view.reload_catalog)
        self.ai_view.inventory_replenished.connect(self.reports_view.refresh_analytics)
        self.stacked_widget.addWidget(self.ai_view)

        # Page 7: Settings & Backup (Live Settings & Disaster Recovery Engine)
        self.settings_view = SettingsView(self.db_manager, parent=self)
        self.settings_view.settings_changed.connect(self.dashboard_view.refresh_stats)
        self.settings_view.settings_changed.connect(self.reports_view.refresh_analytics)

        # Cross-module cascade when database is restored
        self.settings_view.database_restored.connect(self.dashboard_view.refresh_stats)
        self.settings_view.database_restored.connect(self.products_view.refresh_catalog)
        self.settings_view.database_restored.connect(self.inventory_view.refresh_inventory)
        self.settings_view.database_restored.connect(self.pos_view.reload_catalog)
        self.settings_view.database_restored.connect(self.sales_view.refresh_sales)
        self.settings_view.database_restored.connect(self.reports_view.refresh_analytics)
        self.settings_view.database_restored.connect(self.ai_view.refresh_forecasts)
        self.stacked_widget.addWidget(self.settings_view)

        root_layout.addWidget(self.stacked_widget, stretch=1)

    def _create_sidebar(self) -> QWidget:
        sidebar = QWidget(self)
        sidebar.setObjectName("SidebarWidget")
        sidebar.setFixedWidth(200)

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(6, 12, 6, 10)
        layout.setSpacing(3)

        # Brand header
        brand_frame = QFrame()
        brand_frame.setObjectName("SidebarBrandFrame")
        brand_layout = QVBoxLayout(brand_frame)
        brand_layout.setContentsMargins(4, 0, 4, 0)
        brand_layout.setSpacing(2)

        logo_label = QLabel("🛒 SMART GROCERY")
        logo_label.setObjectName("SidebarLogoLabel")
        sub_label = QLabel("Retail & POS System")
        sub_label.setObjectName("SidebarSubLabel")

        brand_layout.addWidget(logo_label)
        brand_layout.addWidget(sub_label)
        layout.addWidget(brand_frame)
        layout.addSpacing(6)

        # Navigation Buttons Group
        self.nav_button_group = QButtonGroup(self)
        self.nav_button_group.setExclusive(True)

        nav_items = [
            ("📊  Dashboard", 0),
            ("🏷️  Products & Categories", 1),
            ("📦  Inventory & Stock", 2),
            ("🛒  Point of Sale (POS)", 3),
            ("📄  Sales & Invoices", 4),
            ("📈  Reports & Analytics", 5),
            ("🤖  AI Insights & Forecast", 6),
            ("⚙️  Settings", 7),
        ]

        self.nav_buttons: list[QPushButton] = []
        for label_text, page_index in nav_items:
            btn = QPushButton(label_text)
            btn.setProperty("class", "nav-btn")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)

            if page_index == 0:
                btn.setChecked(True)

            self.nav_button_group.addButton(btn, page_index)
            self.nav_buttons.append(btn)
            layout.addWidget(btn)

        self.nav_button_group.idClicked.connect(self._on_navigation_changed)

        layout.addStretch()

        # Sidebar Footer: Operator info & Logout
        user_frame = QFrame()
        user_frame.setObjectName("SidebarUserFrame")
        user_layout = QVBoxLayout(user_frame)
        user_layout.setContentsMargins(4, 6, 4, 2)
        user_layout.setSpacing(3)

        self.sidebar_user_name = QLabel("👤 Store Administrator")
        self.sidebar_user_name.setObjectName("SidebarUserName")
        self.sidebar_user_role = QLabel("Administrator • Local System")
        self.sidebar_user_role.setObjectName("SidebarUserRole")

        self.logout_btn = QPushButton("🚪  Log Out")
        self.logout_btn.setStyleSheet("""
            QPushButton {
                background: #1E293B;
                color: #CBD5E1;
                border: 1px solid #334155;
                border-radius: 5px;
                padding: 4px 8px;
                font-size: 11px;
                font-weight: 600;
            }
            QPushButton:hover {
                background: #DC2626;
                color: #FFFFFF;
                border-color: #DC2626;
            }
        """)
        self.logout_btn.clicked.connect(self.handle_logout)

        user_layout.addWidget(self.sidebar_user_name)
        user_layout.addWidget(self.sidebar_user_role)
        user_layout.addWidget(self.logout_btn)
        layout.addWidget(user_frame)

        return sidebar

    def set_current_user(self, user: dict) -> None:
        """Set active authenticated user and update sidebar identity displays."""
        self.current_user = user
        name = user.get("full_name") or user.get("username") or "Store Administrator"
        role = user.get("role", "admin").capitalize()
        self.sidebar_user_name.setText(f"👤 {name}")
        self.sidebar_user_role.setText(f"{role} • Local System")

    def handle_logout(self) -> None:
        """Prompt confirmation, close current session, and show offline login dialog."""
        reply = QMessageBox.question(
            self,
            "Sign Out",
            "Are you sure you want to log out of Smart Grocery?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.hide()
            dialog = LoginDialog(db_manager=self.db_manager)
            if dialog.exec() == LoginDialog.DialogCode.Accepted:
                if dialog.authenticated_user:
                    self.set_current_user(dialog.authenticated_user)
                self.show()
                self.dashboard_view.refresh_stats()
            else:
                from PySide6.QtWidgets import QApplication
                app = QApplication.instance()
                if app:
                    app.quit()

    def _setup_status_bar(self) -> None:
        status_bar = QStatusBar(self)
        self.setStatusBar(status_bar)

        left_label = QLabel("Smart Grocery POS • Ready")
        
        store_name = "Smart Grocery Store"
        if self.db_manager:
            try:
                with self.db_manager.read_only() as conn:
                    store_name = get_setting(conn, "store_name", "Smart Grocery Store")
            except Exception:
                pass

        center_label = QLabel(f"🏪 {store_name}")
        right_label = QLabel("🟢 Offline Mode Active")

        left_label.setStyleSheet("color: #475569; padding-left: 8px; font-weight: 500;")
        center_label.setStyleSheet("color: #0D9488; font-weight: 600;")
        right_label.setStyleSheet("color: #065F46; padding-right: 8px; font-weight: 600;")

        status_bar.addWidget(left_label, 1)
        status_bar.addWidget(center_label, 1)
        status_bar.addPermanentWidget(right_label)

    def _on_navigation_changed(self, page_index: int) -> None:
        """Switch the current stacked page when a navigation button is clicked."""
        if 0 <= page_index < self.stacked_widget.count():
            self.stacked_widget.setCurrentIndex(page_index)
            if page_index == 0:
                self.dashboard_view.refresh_stats()
            elif page_index == 1:
                self.products_view.refresh_catalog()
            elif page_index == 2:
                self.inventory_view.refresh_inventory()
            elif page_index == 3:
                self.pos_view.reload_catalog()
                self.pos_view.barcode_input.setFocus()
            elif page_index == 4:
                self.sales_view.refresh_sales()
            elif page_index == 5:
                self.reports_view.refresh_analytics()
            elif page_index == 6:
                self.ai_view.refresh_forecasts()
            elif page_index == 7:
                self.settings_view.refresh_settings_view()

    def _on_global_barcode_scanned(self, barcode: str) -> None:
        """Handle globally intercepted barcode scan from handheld USB scanner."""
        # Switch to POS view if on another tab
        if self.stacked_widget.currentIndex() != 3:
            self.stacked_widget.setCurrentIndex(3)
            if len(self.nav_buttons) > 3:
                self.nav_buttons[3].setChecked(True)

        self.pos_view.handle_scanned_barcode(barcode)
