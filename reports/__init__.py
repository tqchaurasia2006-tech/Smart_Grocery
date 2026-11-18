"""Reporting and invoice generation layer for Smart Grocery.

Contains daily/weekly sales aggregation, inventory movement auditing,
ReportLab PDF invoice rendering, and physical printer support.
"""

from reports.analytics_service import (
    CategoryPerformance,
    DailyTrendPoint,
    HourlyTrafficPoint,
    PaymentBreakdown,
    ProductSalesPerformance,
    SalesAnalyticsService,
    TurnoverSummary,
    get_reports_directory,
)
from reports.invoice_generator import InvoiceGenerator, get_invoices_directory
from reports.printer_service import open_pdf_in_system_viewer, prompt_print_dialog
from reports.sales_service import (
    SaleDetail,
    SaleItemDetail,
    SaleRecord,
    SalesHistoryService,
)

__all__ = [
    "InvoiceGenerator",
    "get_invoices_directory",
    "SalesHistoryService",
    "SaleRecord",
    "SaleDetail",
    "SaleItemDetail",
    "open_pdf_in_system_viewer",
    "prompt_print_dialog",
    "SalesAnalyticsService",
    "TurnoverSummary",
    "DailyTrendPoint",
    "CategoryPerformance",
    "ProductSalesPerformance",
    "HourlyTrafficPoint",
    "PaymentBreakdown",
    "get_reports_directory",
]
