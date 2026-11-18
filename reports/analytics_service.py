"""Sales analytics and business intelligence service for Smart Grocery.

Provides structured aggregations, daily trends, category contributions,
hourly peak-store distributions, product performance metrics, CSV ledger exports
powered by Pandas, and executive PDF reporting powered by ReportLab.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
import os
from pathlib import Path
import sqlite3
from typing import Any

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch, mm
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from database.connection import DatabaseManager, get_default_db_path
from database.repository import get_setting


def get_reports_directory() -> Path:
    """Resolve and create the analytical reports storage directory in %LOCALAPPDATA%."""
    db_path = get_default_db_path()
    reports_dir = db_path.parent / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    return reports_dir


@dataclass
class TurnoverSummary:
    """Executive KPI snapshot for a specified date range."""
    start_date: str
    end_date: str
    total_orders: int
    total_items_sold: Decimal
    gross_subtotal: Decimal
    total_discount: Decimal
    total_tax: Decimal
    net_revenue: Decimal
    average_order_value: Decimal
    total_cogs: Decimal
    gross_profit: Decimal
    gross_profit_margin_pct: Decimal


@dataclass
class DailyTrendPoint:
    """Daily revenue and transaction volume data point for time-series charts."""
    date_str: str
    day_name: str
    revenue: Decimal
    orders_count: int
    items_sold: Decimal


@dataclass
class CategoryPerformance:
    """Revenue and volume contribution per grocery category."""
    category_name: str
    orders_count: int
    items_sold: Decimal
    total_revenue: Decimal
    share_pct: Decimal


@dataclass
class ProductSalesPerformance:
    """Product performance ranking with volume, turnover, and gross profit margin."""
    product_id: int
    product_name: str
    category_name: str
    unit: str
    quantity_sold: Decimal
    gross_revenue: Decimal
    cost_of_goods: Decimal
    gross_profit: Decimal
    margin_pct: Decimal


@dataclass
class HourlyTrafficPoint:
    """Store customer traffic and sales volume for a specific hour of day (0-23)."""
    hour: int
    label: str
    orders_count: int
    total_revenue: Decimal


@dataclass
class PaymentBreakdown:
    """Turnover and transaction count breakdown per payment tender."""
    payment_method: str
    orders_count: int
    total_amount: Decimal
    percentage: Decimal


class SalesAnalyticsService:
    """Comprehensive retail business intelligence and analytical reporting engine."""

    def __init__(self, db_manager: DatabaseManager) -> None:
        self.db_manager = db_manager
        self.reports_dir = get_reports_directory()

    @staticmethod
    def get_date_range_bounds(
        preset: str,
        custom_start: str | None = None,
        custom_end: str | None = None,
    ) -> tuple[str, str]:
        """Convert a user preset selection into (start_date, end_date) in 'YYYY-MM-DD' format."""
        today = date.today()
        preset_clean = preset.lower().strip()

        if preset_clean == "today":
            start = today
            end = today
        elif preset_clean == "yesterday":
            start = today - timedelta(days=1)
            end = start
        elif preset_clean == "last_7_days":
            start = today - timedelta(days=6)
            end = today
        elif preset_clean == "last_30_days":
            start = today - timedelta(days=29)
            end = today
        elif preset_clean == "this_month":
            start = today.replace(day=1)
            end = today
        elif preset_clean == "all_time":
            start = date(2020, 1, 1)
            end = today
        elif preset_clean == "custom":
            start_str = custom_start or today.strftime("%Y-%m-%d")
            end_str = custom_end or today.strftime("%Y-%m-%d")
            return start_str, end_str
        else:
            # Default to last 7 days
            start = today - timedelta(days=6)
            end = today

        return start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")

    def get_turnover_summary(self, start_date: str, end_date: str) -> TurnoverSummary:
        """Compute aggregate monetary KPIs across all sales completed within the date range."""
        with self.db_manager.read_only() as conn:
            cursor = conn.cursor()

            # 1. Aggregate master sales records
            cursor.execute(
                """
                SELECT 
                    COUNT(sale_id) as total_orders,
                    COALESCE(SUM(CAST(subtotal AS REAL)), 0.0) as gross_subtotal,
                    COALESCE(SUM(CAST(discount AS REAL)), 0.0) as total_discount,
                    COALESCE(SUM(CAST(tax AS REAL)), 0.0) as total_tax,
                    COALESCE(SUM(CAST(total_amount AS REAL)), 0.0) as net_revenue
                FROM sales
                WHERE date(created_at) >= ? AND date(created_at) <= ?;
                """,
                (start_date, end_date),
            )
            s_row = cursor.fetchone()

            total_orders = int(s_row["total_orders"]) if s_row else 0
            gross_subtotal = Decimal(str(round(s_row["gross_subtotal"], 2))) if s_row else Decimal("0.00")
            total_discount = Decimal(str(round(s_row["total_discount"], 2))) if s_row else Decimal("0.00")
            total_tax = Decimal(str(round(s_row["total_tax"], 2))) if s_row else Decimal("0.00")
            net_revenue = Decimal(str(round(s_row["net_revenue"], 2))) if s_row else Decimal("0.00")

            # 2. Aggregate line items and cost of goods sold (COGS)
            cursor.execute(
                """
                SELECT 
                    COALESCE(SUM(si.quantity), 0.0) as total_items_sold,
                    COALESCE(SUM(si.quantity * CAST(p.purchase_price AS REAL)), 0.0) as total_cogs
                FROM sale_items si
                JOIN sales s ON si.sale_id = s.sale_id
                JOIN products p ON si.product_id = p.product_id
                WHERE date(s.created_at) >= ? AND date(s.created_at) <= ?;
                """,
                (start_date, end_date),
            )
            i_row = cursor.fetchone()

            total_items_sold = Decimal(str(round(i_row["total_items_sold"], 2))) if i_row else Decimal("0.00")
            total_cogs = Decimal(str(round(i_row["total_cogs"], 2))) if i_row else Decimal("0.00")

            # Derived KPI metrics
            average_order_value = (
                (net_revenue / Decimal(total_orders)).quantize(Decimal("0.01"))
                if total_orders > 0
                else Decimal("0.00")
            )
            gross_profit = (net_revenue - total_cogs).quantize(Decimal("0.01"))
            gross_profit_margin_pct = (
                ((gross_profit / net_revenue) * Decimal("100")).quantize(Decimal("0.1"))
                if net_revenue > Decimal("0.00")
                else Decimal("0.0")
            )

            return TurnoverSummary(
                start_date=start_date,
                end_date=end_date,
                total_orders=total_orders,
                total_items_sold=total_items_sold,
                gross_subtotal=gross_subtotal,
                total_discount=total_discount,
                total_tax=total_tax,
                net_revenue=net_revenue,
                average_order_value=average_order_value,
                total_cogs=total_cogs,
                gross_profit=gross_profit,
                gross_profit_margin_pct=gross_profit_margin_pct,
            )

    def get_daily_sales_trend(self, start_date: str, end_date: str) -> list[DailyTrendPoint]:
        """Fetch continuous time-series daily sales totals and order counts."""
        with self.db_manager.read_only() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT 
                    date(s.created_at) as sale_date,
                    COUNT(s.sale_id) as order_count,
                    COALESCE(SUM(CAST(s.total_amount AS REAL)), 0.0) as daily_revenue,
                    COALESCE((
                        SELECT SUM(si.quantity)
                        FROM sale_items si
                        JOIN sales s2 ON si.sale_id = s2.sale_id
                        WHERE date(s2.created_at) = date(s.created_at)
                    ), 0.0) as daily_items
                FROM sales s
                WHERE date(s.created_at) >= ? AND date(s.created_at) <= ?
                GROUP BY date(s.created_at)
                ORDER BY sale_date ASC;
                """,
                (start_date, end_date),
            )
            rows = {row["sale_date"]: row for row in cursor.fetchall()}

        # Build continuous date list for intervals up to 90 days to avoid timeline gaps
        try:
            d_start = datetime.strptime(start_date, "%Y-%m-%d").date()
            d_end = datetime.strptime(end_date, "%Y-%m-%d").date()
            delta_days = (d_end - d_start).days
        except Exception:
            delta_days = -1

        points: list[DailyTrendPoint] = []
        if 0 <= delta_days <= 90:
            current = d_start
            while current <= d_end:
                date_key = current.strftime("%Y-%m-%d")
                row = rows.get(date_key)
                if row:
                    points.append(
                        DailyTrendPoint(
                            date_str=date_key,
                            day_name=current.strftime("%a"),
                            revenue=Decimal(str(round(row["daily_revenue"], 2))),
                            orders_count=int(row["order_count"]),
                            items_sold=Decimal(str(round(row["daily_items"], 2))),
                        )
                    )
                else:
                    points.append(
                        DailyTrendPoint(
                            date_str=date_key,
                            day_name=current.strftime("%a"),
                            revenue=Decimal("0.00"),
                            orders_count=0,
                            items_sold=Decimal("0.00"),
                        )
                    )
                current += timedelta(days=1)
        else:
            for date_key, row in sorted(rows.items()):
                dt = datetime.strptime(date_key, "%Y-%m-%d").date()
                points.append(
                    DailyTrendPoint(
                        date_str=date_key,
                        day_name=dt.strftime("%a"),
                        revenue=Decimal(str(round(row["daily_revenue"], 2))),
                        orders_count=int(row["order_count"]),
                        items_sold=Decimal(str(round(row["daily_items"], 2))),
                    )
                )

        return points

    def get_category_distribution(self, start_date: str, end_date: str) -> list[CategoryPerformance]:
        """Compute sales revenue and percentage market share per product category."""
        with self.db_manager.read_only() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT 
                    COALESCE(c.name, 'Uncategorized') as category_name,
                    COUNT(DISTINCT s.sale_id) as orders_count,
                    COALESCE(SUM(si.quantity), 0.0) as items_sold,
                    COALESCE(SUM(CAST(si.line_total AS REAL)), 0.0) as total_revenue
                FROM sale_items si
                JOIN sales s ON si.sale_id = s.sale_id
                JOIN products p ON si.product_id = p.product_id
                LEFT JOIN categories c ON p.category_id = c.category_id
                WHERE date(s.created_at) >= ? AND date(s.created_at) <= ?
                GROUP BY category_name
                ORDER BY total_revenue DESC;
                """,
                (start_date, end_date),
            )
            raw_data = cursor.fetchall()

        total_gross = sum((row["total_revenue"] for row in raw_data), 0.0)
        total_gross_dec = Decimal(str(round(total_gross, 2)))

        results: list[CategoryPerformance] = []
        for row in raw_data:
            rev = Decimal(str(round(row["total_revenue"], 2)))
            share = (
                ((rev / total_gross_dec) * Decimal("100")).quantize(Decimal("0.1"))
                if total_gross_dec > Decimal("0.00")
                else Decimal("0.0")
            )
            results.append(
                CategoryPerformance(
                    category_name=row["category_name"],
                    orders_count=int(row["orders_count"]),
                    items_sold=Decimal(str(round(row["items_sold"], 2))),
                    total_revenue=rev,
                    share_pct=share,
                )
            )

        return results

    def get_top_selling_products(
        self,
        start_date: str,
        end_date: str,
        limit: int = 15,
        sort_by: str = "revenue",
    ) -> list[ProductSalesPerformance]:
        """Rank products by sales turnover or volume sold with profit margin contribution."""
        order_col = "gross_revenue" if sort_by.lower() == "revenue" else "quantity_sold"

        with self.db_manager.read_only() as conn:
            cursor = conn.cursor()
            query = f"""
                SELECT 
                    p.product_id,
                    p.name as product_name,
                    p.unit,
                    COALESCE(c.name, 'General') as category_name,
                    COALESCE(SUM(si.quantity), 0.0) as quantity_sold,
                    COALESCE(SUM(CAST(si.line_total AS REAL)), 0.0) as gross_revenue,
                    COALESCE(SUM(si.quantity * CAST(p.purchase_price AS REAL)), 0.0) as cost_of_goods
                FROM sale_items si
                JOIN sales s ON si.sale_id = s.sale_id
                JOIN products p ON si.product_id = p.product_id
                LEFT JOIN categories c ON p.category_id = c.category_id
                WHERE date(s.created_at) >= ? AND date(s.created_at) <= ?
                GROUP BY p.product_id, p.name, p.unit, category_name
                ORDER BY {order_col} DESC
                LIMIT ?;
            """
            cursor.execute(query, (start_date, end_date, limit))
            rows = cursor.fetchall()

        products: list[ProductSalesPerformance] = []
        for r in rows:
            rev = Decimal(str(round(r["gross_revenue"], 2)))
            cogs = Decimal(str(round(r["cost_of_goods"], 2)))
            profit = (rev - cogs).quantize(Decimal("0.01"))
            margin = (
                ((profit / rev) * Decimal("100")).quantize(Decimal("0.1"))
                if rev > Decimal("0.00")
                else Decimal("0.0")
            )
            products.append(
                ProductSalesPerformance(
                    product_id=r["product_id"],
                    product_name=r["product_name"],
                    category_name=r["category_name"],
                    unit=r["unit"],
                    quantity_sold=Decimal(str(round(r["quantity_sold"], 2))),
                    gross_revenue=rev,
                    cost_of_goods=cogs,
                    gross_profit=profit,
                    margin_pct=margin,
                )
            )

        return products

    def get_hourly_distribution(self, start_date: str, end_date: str) -> list[HourlyTrafficPoint]:
        """Aggregate store transaction frequency and volume across 24 hourly periods."""
        with self.db_manager.read_only() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT 
                    CAST(strftime('%H', s.created_at) AS INTEGER) as sale_hour,
                    COUNT(s.sale_id) as orders_count,
                    COALESCE(SUM(CAST(s.total_amount AS REAL)), 0.0) as total_revenue
                FROM sales s
                WHERE date(s.created_at) >= ? AND date(s.created_at) <= ?
                GROUP BY sale_hour
                ORDER BY sale_hour ASC;
                """,
                (start_date, end_date),
            )
            hour_map = {row["sale_hour"]: row for row in cursor.fetchall()}

        points: list[HourlyTrafficPoint] = []
        for h in range(24):
            # Format 12-hour AM/PM label
            if h == 0:
                label = "12 AM"
            elif h < 12:
                label = f"{h} AM"
            elif h == 12:
                label = "12 PM"
            else:
                label = f"{h - 12} PM"

            if h in hour_map:
                row = hour_map[h]
                points.append(
                    HourlyTrafficPoint(
                        hour=h,
                        label=label,
                        orders_count=int(row["orders_count"]),
                        total_revenue=Decimal(str(round(row["total_revenue"], 2))),
                    )
                )
            else:
                points.append(
                    HourlyTrafficPoint(
                        hour=h,
                        label=label,
                        orders_count=0,
                        total_revenue=Decimal("0.00"),
                    )
                )

        return points

    def get_payment_method_breakdown(self, start_date: str, end_date: str) -> list[PaymentBreakdown]:
        """Calculate turnover volume and proportion per payment method."""
        with self.db_manager.read_only() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT 
                    payment_method,
                    COUNT(sale_id) as orders_count,
                    COALESCE(SUM(CAST(total_amount AS REAL)), 0.0) as total_amount
                FROM sales
                WHERE date(created_at) >= ? AND date(created_at) <= ?
                GROUP BY payment_method
                ORDER BY total_amount DESC;
                """,
                (start_date, end_date),
            )
            rows = cursor.fetchall()

        total_sum = sum((r["total_amount"] for r in rows), 0.0)
        total_sum_dec = Decimal(str(round(total_sum, 2)))

        breakdowns: list[PaymentBreakdown] = []
        for r in rows:
            amt = Decimal(str(round(r["total_amount"], 2)))
            pct = (
                ((amt / total_sum_dec) * Decimal("100")).quantize(Decimal("0.1"))
                if total_sum_dec > Decimal("0.00")
                else Decimal("0.0")
            )
            breakdowns.append(
                PaymentBreakdown(
                    payment_method=r["payment_method"].upper(),
                    orders_count=int(r["orders_count"]),
                    total_amount=amt,
                    percentage=pct,
                )
            )

        return breakdowns

    def export_sales_ledger_csv(
        self,
        start_date: str,
        end_date: str,
        output_path: str | Path | None = None,
    ) -> Path:
        """Export comprehensive transaction ledger with line items to CSV using Pandas."""
        if not output_path:
            clean_start = start_date.replace("-", "")
            clean_end = end_date.replace("-", "")
            output_file = self.reports_dir / f"Sales_Ledger_{clean_start}_{clean_end}.csv"
        else:
            output_file = Path(output_path)

        output_file.parent.mkdir(parents=True, exist_ok=True)

        with self.db_manager.read_only() as conn:
            query = """
                SELECT 
                    s.invoice_number AS "Invoice Number",
                    s.created_at AS "Date Time",
                    COALESCE(s.customer_name, 'Walk-in Customer') AS "Customer Name",
                    COALESCE(s.customer_phone, '') AS "Customer Phone",
                    UPPER(s.payment_method) AS "Payment Method",
                    COALESCE(c.name, 'General') AS "Category",
                    si.product_name AS "Product Name",
                    si.quantity AS "Quantity",
                    si.unit_price AS "Unit Price",
                    si.line_total AS "Line Total",
                    s.subtotal AS "Invoice Subtotal",
                    s.discount AS "Invoice Discount",
                    s.tax AS "Invoice Tax",
                    s.total_amount AS "Invoice Total Net"
                FROM sales s
                JOIN sale_items si ON s.sale_id = si.sale_id
                JOIN products p ON si.product_id = p.product_id
                LEFT JOIN categories c ON p.category_id = c.category_id
                WHERE date(s.created_at) >= ? AND date(s.created_at) <= ?
                ORDER BY s.created_at ASC, s.sale_id ASC, si.sale_item_id ASC;
            """
            df = pd.read_sql_query(query, conn, params=(start_date, end_date))

        df.to_csv(output_file, index=False, encoding="utf-8")
        return output_file

    def export_summary_pdf(
        self,
        start_date: str,
        end_date: str,
        output_path: str | Path | None = None,
    ) -> Path:
        """Generate a branded A4 Executive Business Intelligence Summary Report PDF."""
        if not output_path:
            clean_start = start_date.replace("-", "")
            clean_end = end_date.replace("-", "")
            file_path = self.reports_dir / f"Analytics_Report_{clean_start}_{clean_end}.pdf"
        else:
            file_path = Path(output_path)

        file_path.parent.mkdir(parents=True, exist_ok=True)

        # Query analytical sections
        summary = self.get_turnover_summary(start_date, end_date)
        categories = self.get_category_distribution(start_date, end_date)
        top_products = self.get_top_selling_products(start_date, end_date, limit=10)
        payments = self.get_payment_method_breakdown(start_date, end_date)

        # Store profile
        with self.db_manager.read_only() as conn:
            store_name = get_setting(conn, "store_name", "Smart Grocery Store")
            store_address = get_setting(conn, "store_address", "Main Market, City Center")
            store_phone = get_setting(conn, "store_phone", "+91 98765 43210")
            currency = get_setting(conn, "currency_symbol", "₹")

        # Setup Document Template
        doc = SimpleDocTemplate(
            str(file_path),
            pagesize=A4,
            leftMargin=36,
            rightMargin=36,
            topMargin=36,
            bottomMargin=36,
        )

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "ReportTitle",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=16,
            leading=20,
            textColor=colors.HexColor("#0F172A"),
        )
        subtitle_style = ParagraphStyle(
            "ReportSubtitle",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=9,
            leading=13,
            textColor=colors.HexColor("#64748B"),
        )
        section_heading = ParagraphStyle(
            "SectionHeading",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=12,
            leading=15,
            textColor=colors.HexColor("#0D9488"),
        )
        body_style = ParagraphStyle(
            "ReportBody",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=8,
            leading=11,
            textColor=colors.HexColor("#334155"),
        )
        table_hdr_style = ParagraphStyle(
            "TableHdr",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=10,
            textColor=colors.HexColor("#FFFFFF"),
        )

        story: list[Any] = []

        # 1. Document Header
        header_data = [
            [
                Paragraph(f"<b>{store_name}</b><br/>{store_address}<br/>Phone: {store_phone}", subtitle_style),
                Paragraph(
                    f"<b>RETAIL SALES & ANALYTICS REPORT</b><br/>"
                    f"Period: <b>{summary.start_date}</b> to <b>{summary.end_date}</b><br/>"
                    f"Generated: {datetime.now().strftime('%d-%b-%Y %I:%M %p')}",
                    ParagraphStyle("RightHdr", parent=subtitle_style, alignment=2),
                ),
            ]
        ]
        hdr_table = Table(header_data, colWidths=[270, 250])
        hdr_table.setStyle(
            TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ])
        )
        story.append(hdr_table)
        story.append(Spacer(1, 8))
        story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#0D9488"), spaceAfter=12))

        # 2. Key Executive Performance Indicators
        story.append(Paragraph("1. Executive Turnover & Margin Summary", section_heading))
        story.append(Spacer(1, 6))

        kpi_data = [
            [
                Paragraph("<b>Total Net Revenue</b>", body_style),
                Paragraph(f"<b>{currency} {summary.net_revenue:,.2f}</b>", body_style),
                Paragraph("<b>Total Orders</b>", body_style),
                Paragraph(f"<b>{summary.total_orders}</b> Bills", body_style),
            ],
            [
                Paragraph("<b>Gross Catalog Subtotal</b>", body_style),
                Paragraph(f"{currency} {summary.gross_subtotal:,.2f}", body_style),
                Paragraph("<b>Average Order Value</b>", body_style),
                Paragraph(f"{currency} {summary.average_order_value:,.2f}", body_style),
            ],
            [
                Paragraph("<b>Promotional Discounts</b>", body_style),
                Paragraph(f"{currency} {summary.total_discount:,.2f}", body_style),
                Paragraph("<b>Estimated Gross Profit</b>", body_style),
                Paragraph(f"<b>{currency} {summary.gross_profit:,.2f}</b>", body_style),
            ],
            [
                Paragraph("<b>Collected Taxes (GST)</b>", body_style),
                Paragraph(f"{currency} {summary.total_tax:,.2f}", body_style),
                Paragraph("<b>Gross Profit Margin</b>", body_style),
                Paragraph(f"<b>{summary.gross_profit_margin_pct}%</b>", body_style),
            ],
            [
                Paragraph("<b>Total Units Sold</b>", body_style),
                Paragraph(f"{summary.total_items_sold:,.2f} units", body_style),
                Paragraph("<b>Cost of Goods Sold (COGS)</b>", body_style),
                Paragraph(f"{currency} {summary.total_cogs:,.2f}", body_style),
            ],
        ]

        kpi_table = Table(kpi_data, colWidths=[140, 120, 140, 120])
        kpi_table.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ])
        )
        story.append(kpi_table)
        story.append(Spacer(1, 14))

        # 3. Top Performing Products Table
        story.append(Paragraph("2. Top Performing Products by Revenue", section_heading))
        story.append(Spacer(1, 6))

        prod_headers = [
            Paragraph("Rank", table_hdr_style),
            Paragraph("Product Name", table_hdr_style),
            Paragraph("Category", table_hdr_style),
            Paragraph("Qty Sold", table_hdr_style),
            Paragraph(f"Revenue ({currency})", table_hdr_style),
            Paragraph(f"Gross Profit ({currency})", table_hdr_style),
            Paragraph("Margin %", table_hdr_style),
        ]
        prod_rows = [prod_headers]

        if not top_products:
            prod_rows.append([
                Paragraph("-", body_style),
                Paragraph("No sales recorded in this interval.", body_style),
                Paragraph("-", body_style),
                Paragraph("-", body_style),
                Paragraph("-", body_style),
                Paragraph("-", body_style),
                Paragraph("-", body_style),
            ])
        else:
            for idx, p in enumerate(top_products, start=1):
                prod_rows.append([
                    Paragraph(f"#{idx}", body_style),
                    Paragraph(f"<b>{p.product_name}</b>", body_style),
                    Paragraph(p.category_name, body_style),
                    Paragraph(f"{p.quantity_sold} {p.unit}", body_style),
                    Paragraph(f"{p.gross_revenue:,.2f}", body_style),
                    Paragraph(f"{p.gross_profit:,.2f}", body_style),
                    Paragraph(f"{p.margin_pct}%", body_style),
                ])

        prod_table = Table(prod_rows, colWidths=[35, 145, 95, 60, 65, 70, 50])
        prod_table.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#FFFFFF"), colors.HexColor("#F8FAFC")]),
            ])
        )
        story.append(prod_table)
        story.append(Spacer(1, 14))

        # 4. Category Contribution & Payment Methods
        story.append(Paragraph("3. Category Breakdown & Tender Methods", section_heading))
        story.append(Spacer(1, 6))

        # Categories sub-table
        cat_headers = [
            Paragraph("Category", table_hdr_style),
            Paragraph("Items Sold", table_hdr_style),
            Paragraph(f"Revenue ({currency})", table_hdr_style),
            Paragraph("Share %", table_hdr_style),
        ]
        cat_rows = [cat_headers]
        if not categories:
            cat_rows.append([Paragraph("None", body_style), Paragraph("0", body_style), Paragraph("0.00", body_style), Paragraph("0%", body_style)])
        else:
            for c in categories:
                cat_rows.append([
                    Paragraph(f"<b>{c.category_name}</b>", body_style),
                    Paragraph(f"{c.items_sold}", body_style),
                    Paragraph(f"{c.total_revenue:,.2f}", body_style),
                    Paragraph(f"{c.share_pct}%", body_style),
                ])

        cat_table = Table(cat_rows, colWidths=[100, 50, 65, 45])
        cat_table.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0D9488")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#FFFFFF"), colors.HexColor("#F8FAFC")]),
            ])
        )

        # Payment sub-table
        pay_headers = [
            Paragraph("Tender Method", table_hdr_style),
            Paragraph("Orders", table_hdr_style),
            Paragraph(f"Total ({currency})", table_hdr_style),
            Paragraph("Share %", table_hdr_style),
        ]
        pay_rows = [pay_headers]
        if not payments:
            pay_rows.append([Paragraph("None", body_style), Paragraph("0", body_style), Paragraph("0.00", body_style), Paragraph("0%", body_style)])
        else:
            for py in payments:
                pay_rows.append([
                    Paragraph(f"<b>{py.payment_method}</b>", body_style),
                    Paragraph(f"{py.orders_count}", body_style),
                    Paragraph(f"{py.total_amount:,.2f}", body_style),
                    Paragraph(f"{py.percentage}%", body_style),
                ])

        pay_table = Table(pay_rows, colWidths=[90, 45, 65, 45])
        pay_table.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#FFFFFF"), colors.HexColor("#F8FAFC")]),
            ])
        )

        side_by_side = Table(
            [[cat_table, Paragraph("", body_style), pay_table]],
            colWidths=[260, 10, 250],
        )
        side_by_side.setStyle(
            TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ])
        )
        story.append(side_by_side)
        story.append(Spacer(1, 14))

        # Footer Notice
        story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#CBD5E1"), spaceAfter=6))
        story.append(
            Paragraph(
                "Smart Grocery Management System — Confidential Business Intelligence Record. "
                "All monetary values reflect frozen transaction history snapshots.",
                ParagraphStyle("ReportFooter", parent=subtitle_style, alignment=1, fontSize=7),
            )
        )

        doc.build(story)
        return file_path
