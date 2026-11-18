"""User interface layer for Smart Grocery.

Contains PySide6 desktop views, components, dialogs, and styling.
"""

from ui.ai_view import AIForecastingView
from ui.inventory_view import AdjustStockDialog, InventoryView, ReceiveStockDialog
from ui.main_window import DashboardView, MainWindow, MetricCard, ModulePlaceholderWidget
from ui.pos_view import CheckoutSuccessDialog, PosView
from ui.products_view import CategoryManagementDialog, ProductDialog, ProductsView
from ui.reports_view import ReportsView
from ui.sales_view import InvoicePreviewDialog, SalesView
from ui.settings_view import SettingsView
from ui.styles import APP_STYLESHEET

__all__ = [
    "MainWindow",
    "DashboardView",
    "MetricCard",
    "ModulePlaceholderWidget",
    "ProductsView",
    "ProductDialog",
    "CategoryManagementDialog",
    "InventoryView",
    "ReceiveStockDialog",
    "AdjustStockDialog",
    "PosView",
    "CheckoutSuccessDialog",
    "SalesView",
    "InvoicePreviewDialog",
    "ReportsView",
    "AIForecastingView",
    "SettingsView",
    "APP_STYLESHEET",
]
