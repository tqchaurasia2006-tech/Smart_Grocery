"""Invoice generation engine using ReportLab for Smart Grocery.

Produces professional PDF invoices in both 80mm thermal receipt format
and standard A4 document formats, preserving historical price snapshots
and store details in Windows %LOCALAPPDATA%.
"""

from decimal import Decimal
import os
from pathlib import Path
from typing import Any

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

from database.connection import get_default_db_path
from database.repository import get_setting


def get_invoices_directory() -> Path:
    """Resolve and create the invoice PDF storage directory in %LOCALAPPDATA%."""
    db_path = get_default_db_path()
    invoices_dir = db_path.parent / "invoices"
    invoices_dir.mkdir(parents=True, exist_ok=True)
    return invoices_dir


class InvoiceGenerator:
    """Generates PDF receipt and tax invoice documents."""

    def __init__(self, db_manager: Any) -> None:
        self.db_manager = db_manager
        self.invoices_dir = get_invoices_directory()

    def _get_store_profile(self) -> dict[str, str]:
        """Fetch store settings for invoice headers and footers."""
        with self.db_manager.read_only() as conn:
            return {
                "name": get_setting(conn, "store_name", "Smart Grocery Store"),
                "address": get_setting(conn, "store_address", "Main Market, City Center"),
                "phone": get_setting(conn, "store_phone", "+91 98765 43210"),
                "gstin": get_setting(conn, "store_gstin", ""),
                "currency": get_setting(conn, "currency_symbol", "₹"),
                "footer": get_setting(
                    conn,
                    "invoice_footer",
                    "Thank you for shopping with us! Please visit again.",
                ),
            }

    def generate_thermal_receipt(self, sale_data: dict[str, Any], output_path: str | Path | None = None) -> Path:
        """Generate an 80mm thermal receipt PDF suitable for POS receipt printers."""
        inv_num = sale_data["invoice_number"]
        if not output_path:
            file_path = self.invoices_dir / f"{inv_num}_thermal.pdf"
        else:
            file_path = Path(output_path)

        store = self._get_store_profile()
        currency = store["currency"]

        # 80mm width = ~226 points; dynamic height calculation based on item count
        item_count = len(sale_data["items"])
        receipt_width = 80 * mm
        receipt_height = max(160 * mm, (120 + item_count * 12) * mm)

        doc = SimpleDocTemplate(
            str(file_path),
            pagesize=(receipt_width, receipt_height),
            leftMargin=4 * mm,
            rightMargin=4 * mm,
            topMargin=6 * mm,
            bottomMargin=6 * mm,
        )

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "StoreTitle",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=13,
            leading=15,
            alignment=1,  # Center
            textColor=colors.HexColor("#0F172A"),
        )
        sub_style = ParagraphStyle(
            "StoreSub",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=8,
            leading=10,
            alignment=1,
            textColor=colors.HexColor("#475569"),
        )
        inv_hdr_style = ParagraphStyle(
            "InvHeader",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=9,
            leading=11,
            alignment=1,
            textColor=colors.HexColor("#0F172A"),
        )
        body_style = ParagraphStyle(
            "ReceiptBody",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=8,
            leading=10,
            textColor=colors.HexColor("#1E293B"),
        )
        body_bold = ParagraphStyle(
            "ReceiptBodyBold",
            parent=body_style,
            fontName="Helvetica-Bold",
        )
        footer_style = ParagraphStyle(
            "ReceiptFooter",
            parent=styles["Normal"],
            fontName="Helvetica-Oblique",
            fontSize=8,
            leading=10,
            alignment=1,
            textColor=colors.HexColor("#64748B"),
        )

        story = []

        # 1. Store Header
        story.append(Paragraph(store["name"].upper(), title_style))
        story.append(Paragraph(store["address"], sub_style))
        if store["phone"]:
            story.append(Paragraph(f"Tel: {store['phone']}", sub_style))
        if store["gstin"]:
            story.append(Paragraph(f"GSTIN: {store['gstin']}", sub_style))

        story.append(Spacer(1, 3 * mm))
        story.append(HRFlowable(width="100%", thickness=0.8, color=colors.HexColor("#CBD5E1"), spaceAfter=2 * mm))

        # 2. Invoice Details
        story.append(Paragraph(f"TAX INVOICE: {inv_num}", inv_hdr_style))
        story.append(Paragraph(f"Date: {sale_data['created_at']}", body_style))
        cust_name = sale_data.get("customer_name") or "Walk-in Customer"
        story.append(Paragraph(f"Customer: {cust_name}", body_style))
        story.append(Paragraph(f"Payment Mode: {sale_data['payment_method'].upper()}", body_style))

        story.append(Spacer(1, 2 * mm))
        story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#CBD5E1"), spaceAfter=2 * mm))

        # 3. Itemized Table
        table_data = [["Item", "Qty", "Price", "Total"]]
        for item in sale_data["items"]:
            name = item["product_name"] if isinstance(item, dict) else item.name
            qty = item["quantity"] if isinstance(item, dict) else item.quantity
            unit = item.get("unit", "") if isinstance(item, dict) else getattr(item, "unit", "")
            price = item["unit_price"] if isinstance(item, dict) else item.unit_price
            tot = item["line_total"] if isinstance(item, dict) else item.line_total

            table_data.append([
                name,
                f"{float(qty):g}",
                f"{float(price):.2f}",
                f"{float(tot):.2f}",
            ])

        col_widths = [30 * mm, 12 * mm, 14 * mm, 16 * mm]
        t = Table(table_data, colWidths=col_widths)
        t.setStyle(TableStyle([
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 7.5),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
            ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
            ("LINEBELOW", (0, 0), (-1, 0), 0.5, colors.HexColor("#94A3B8")),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ("TOPPADDING", (0, 0), (-1, -1), 2),
        ]))
        story.append(t)

        story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#CBD5E1"), spaceBefore=2 * mm, spaceAfter=2 * mm))

        # 4. Totals Breakdown
        subtotal = float(sale_data["subtotal"])
        discount = float(sale_data.get("discount", 0))
        tax = float(sale_data.get("tax", 0))
        total_amt = float(sale_data["total_amount"])

        totals_data = [["Subtotal:", f"{currency} {subtotal:,.2f}"]]
        if discount > 0:
            totals_data.append(["Discount:", f"- {currency} {discount:,.2f}"])
        if tax > 0:
            totals_data.append(["Tax:", f"+ {currency} {tax:,.2f}"])
        totals_data.append(["NET TOTAL:", f"{currency} {total_amt:,.2f}"])

        totals_table = Table(totals_data, colWidths=[42 * mm, 30 * mm])
        totals_table.setStyle(TableStyle([
            ("FONTNAME", (0, 0), (-1, -2), "Helvetica"),
            ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -2), 8),
            ("FONTSIZE", (0, -1), (-1, -1), 10),
            ("ALIGN", (1, 0), (1, -1), "RIGHT"),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
            ("TOPPADDING", (0, 0), (-1, -1), 1),
            ("TEXTCOLOR", (0, -1), (-1, -1), colors.HexColor("#0D9488")),
        ]))
        story.append(totals_table)

        # 5. Footer & Barcode reference
        story.append(Spacer(1, 4 * mm))
        story.append(Paragraph(store["footer"], footer_style))
        story.append(Spacer(1, 2 * mm))
        story.append(Paragraph(f"* {inv_num} *", sub_style))

        doc.build(story)
        return file_path

    def generate_a4_invoice(self, sale_data: dict[str, Any], output_path: str | Path | None = None) -> Path:
        """Generate a standard A4 formal tax invoice PDF."""
        inv_num = sale_data["invoice_number"]
        if not output_path:
            file_path = self.invoices_dir / f"{inv_num}_A4.pdf"
        else:
            file_path = Path(output_path)

        store = self._get_store_profile()
        currency = store["currency"]

        doc = SimpleDocTemplate(
            str(file_path),
            pagesize=A4,
            leftMargin=15 * mm,
            rightMargin=15 * mm,
            topMargin=15 * mm,
            bottomMargin=15 * mm,
        )

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "A4StoreTitle",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=20,
            leading=24,
            textColor=colors.HexColor("#0F172A"),
        )
        invoice_title_style = ParagraphStyle(
            "A4InvTitle",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=16,
            leading=20,
            alignment=2,  # Right
            textColor=colors.HexColor("#0D9488"),
        )
        meta_label = ParagraphStyle(
            "MetaLabel",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=9,
            leading=12,
            textColor=colors.HexColor("#475569"),
        )
        meta_val = ParagraphStyle(
            "MetaVal",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=9,
            leading=12,
            textColor=colors.HexColor("#0F172A"),
        )

        story = []

        # 1. Header Grid: Store Info on Left, Invoice Details on Right
        header_table_data = [
            [
                Paragraph(store["name"], title_style),
                Paragraph("TAX INVOICE", invoice_title_style),
            ],
            [
                Paragraph(f"{store['address']}<br/>Phone: {store['phone']}" + (f"<br/>GSTIN: {store['gstin']}" if store['gstin'] else ""), meta_val),
                Paragraph(f"<b>Invoice #:</b> {inv_num}<br/><b>Date:</b> {sale_data['created_at']}<br/><b>Payment:</b> {sale_data['payment_method'].upper()}", meta_val),
            ],
        ]
        hdr_table = Table(header_table_data, colWidths=[100 * mm, 80 * mm])
        hdr_table.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(hdr_table)

        story.append(Spacer(1, 4 * mm))
        story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#0D9488"), spaceAfter=4 * mm))

        # 2. Bill To Customer Box
        cust_name = sale_data.get("customer_name") or "Walk-in Customer"
        cust_phone = sale_data.get("customer_phone") or "—"
        bill_to_data = [
            [Paragraph("<b>BILL TO:</b>", meta_label), Paragraph(f"<b>Customer Name:</b> {cust_name}", meta_val)],
            ["", Paragraph(f"<b>Contact Phone:</b> {cust_phone}", meta_val)],
        ]
        bill_to_table = Table(bill_to_data, colWidths=[25 * mm, 155 * mm])
        bill_to_table.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ]))
        story.append(bill_to_table)

        story.append(Spacer(1, 4 * mm))

        # 3. Itemized Items Table
        items_data = [["#", "Product Description", "Unit", "Qty", f"Price ({currency})", f"Total ({currency})"]]
        for idx, item in enumerate(sale_data["items"], start=1):
            name = item["product_name"] if isinstance(item, dict) else item.name
            qty = item["quantity"] if isinstance(item, dict) else item.quantity
            unit = item.get("unit", "pcs") if isinstance(item, dict) else getattr(item, "unit", "pcs")
            price = item["unit_price"] if isinstance(item, dict) else item.unit_price
            tot = item["line_total"] if isinstance(item, dict) else item.line_total

            items_data.append([
                str(idx),
                name,
                unit,
                f"{float(qty):g}",
                f"{float(price):,.2f}",
                f"{float(tot):,.2f}",
            ])

        items_table = Table(items_data, colWidths=[10 * mm, 80 * mm, 20 * mm, 20 * mm, 25 * mm, 25 * mm])
        items_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F8FAFC")),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
            ("ALIGN", (0, 0), (0, -1), "CENTER"),
            ("ALIGN", (3, 0), (-1, -1), "RIGHT"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(items_table)

        story.append(Spacer(1, 4 * mm))

        # 4. Totals & Summary Block
        subtotal = float(sale_data["subtotal"])
        discount = float(sale_data.get("discount", 0))
        tax = float(sale_data.get("tax", 0))
        total_amt = float(sale_data["total_amount"])

        totals_data = [
            ["Subtotal:", f"{currency} {subtotal:,.2f}"],
            ["Discount:", f"- {currency} {discount:,.2f}"],
            ["Tax Amount:", f"+ {currency} {tax:,.2f}"],
            ["Total Net Payable:", f"{currency} {total_amt:,.2f}"],
        ]
        totals_table = Table(totals_data, colWidths=[40 * mm, 35 * mm])
        totals_table.setStyle(TableStyle([
            ("FONTNAME", (0, 0), (-1, -2), "Helvetica"),
            ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -2), 9),
            ("FONTSIZE", (0, -1), (-1, -1), 11),
            ("ALIGN", (1, 0), (1, -1), "RIGHT"),
            ("TEXTCOLOR", (0, -1), (-1, -1), colors.HexColor("#0D9488")),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("LINEABOVE", (0, -1), (-1, -1), 1, colors.HexColor("#0D9488")),
        ]))

        # Place notes on left, totals on right
        bottom_table_data = [
            [
                Paragraph(f"<b>Terms & Conditions:</b><br/>{store['footer']}<br/><br/><i>This is a computer-generated tax invoice.</i>", meta_val),
                totals_table,
            ]
        ]
        bottom_table = Table(bottom_table_data, colWidths=[105 * mm, 75 * mm])
        bottom_table.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        story.append(bottom_table)

        doc.build(story)
        return file_path
