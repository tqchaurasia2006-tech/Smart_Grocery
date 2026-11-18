"""Sales and invoice history query service for Smart Grocery.

Provides structured queries for completed sales, frozen invoice items,
historical auditing, and date-range filtering.
"""

from dataclasses import dataclass
from decimal import Decimal
import sqlite3
from typing import Any

from database.connection import DatabaseManager


@dataclass
class SaleRecord:
    sale_id: int
    invoice_number: str
    created_at: str
    customer_name: str
    customer_phone: str
    subtotal: Decimal
    discount: Decimal
    tax: Decimal
    total_amount: Decimal
    payment_method: str
    items_count: int


@dataclass
class SaleItemDetail:
    sale_item_id: int
    product_id: int
    product_name: str
    quantity: Decimal
    unit_price: Decimal
    line_total: Decimal


@dataclass
class SaleDetail:
    record: SaleRecord
    items: list[SaleItemDetail]


class SalesHistoryService:
    """Queries sales ledgers and itemized invoice details."""

    def __init__(self, db_manager: DatabaseManager) -> None:
        self.db_manager = db_manager

    def get_sales(
        self,
        search_term: str = "",
        payment_method: str = "all",
        limit: int = 200,
    ) -> list[SaleRecord]:
        """Fetch historical completed sales with item counts and search filtering."""
        with self.db_manager.read_only() as conn:
            cursor = conn.cursor()
            query = """
                SELECT 
                    s.sale_id, s.invoice_number, s.created_at, s.customer_name,
                    s.customer_phone, s.subtotal, s.discount, s.tax,
                    s.total_amount, s.payment_method,
                    COUNT(si.sale_item_id) as items_count
                FROM sales s
                LEFT JOIN sale_items si ON s.sale_id = si.sale_id
                WHERE 1=1
            """
            params: list[Any] = []

            clean_search = search_term.strip()
            if clean_search:
                query += " AND (s.invoice_number LIKE ? OR s.customer_name LIKE ? OR s.customer_phone LIKE ?)"
                wildcard = f"%{clean_search}%"
                params.extend([wildcard, wildcard, wildcard])

            if payment_method and payment_method != "all":
                query += " AND s.payment_method = ?"
                params.append(payment_method.lower())

            query += " GROUP BY s.sale_id ORDER BY s.created_at DESC, s.sale_id DESC LIMIT ?;"
            params.append(limit)

            cursor.execute(query, params)

            sales = []
            for row in cursor.fetchall():
                sales.append(
                    SaleRecord(
                        sale_id=row["sale_id"],
                        invoice_number=row["invoice_number"],
                        created_at=row["created_at"],
                        customer_name=row["customer_name"] or "Walk-in Customer",
                        customer_phone=row["customer_phone"] or "",
                        subtotal=Decimal(row["subtotal"]),
                        discount=Decimal(row["discount"]),
                        tax=Decimal(row["tax"]),
                        total_amount=Decimal(row["total_amount"]),
                        payment_method=row["payment_method"],
                        items_count=row["items_count"],
                    )
                )
            return sales

    def get_sale_detail(self, invoice_number: str) -> SaleDetail | None:
        """Fetch complete master invoice record and frozen line item snapshots."""
        with self.db_manager.read_only() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT 
                    s.sale_id, s.invoice_number, s.created_at, s.customer_name,
                    s.customer_phone, s.subtotal, s.discount, s.tax,
                    s.total_amount, s.payment_method,
                    COUNT(si.sale_item_id) as items_count
                FROM sales s
                LEFT JOIN sale_items si ON s.sale_id = si.sale_id
                WHERE s.invoice_number = ?
                GROUP BY s.sale_id;
                """,
                (invoice_number.strip(),),
            )
            row = cursor.fetchone()
            if not row:
                return None

            record = SaleRecord(
                sale_id=row["sale_id"],
                invoice_number=row["invoice_number"],
                created_at=row["created_at"],
                customer_name=row["customer_name"] or "Walk-in Customer",
                customer_phone=row["customer_phone"] or "",
                subtotal=Decimal(row["subtotal"]),
                discount=Decimal(row["discount"]),
                tax=Decimal(row["tax"]),
                total_amount=Decimal(row["total_amount"]),
                payment_method=row["payment_method"],
                items_count=row["items_count"],
            )

            cursor.execute(
                """
                SELECT sale_item_id, product_id, product_name, quantity, unit_price, line_total
                FROM sale_items
                WHERE sale_id = ?
                ORDER BY sale_item_id ASC;
                """,
                (record.sale_id,),
            )

            items = []
            for i_row in cursor.fetchall():
                items.append(
                    SaleItemDetail(
                        sale_item_id=i_row["sale_item_id"],
                        product_id=i_row["product_id"],
                        product_name=i_row["product_name"],
                        quantity=Decimal(str(i_row["quantity"])),
                        unit_price=Decimal(i_row["unit_price"]),
                        line_total=Decimal(i_row["line_total"]),
                    )
                )

            return SaleDetail(record=record, items=items)
