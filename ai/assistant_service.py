"""Offline natural language AI shop-owner assistant for Smart Grocery.

Provides instant conversational insights into sales, inventory levels,
replenishment requirements, best sellers, and store performance without
requiring external cloud APIs or internet connectivity.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
import re
from typing import Any

from ai.forecasting_service import DemandForecastingService, StockRiskLevel
from database.connection import DatabaseManager
from database.repository import get_setting
from reports.analytics_service import SalesAnalyticsService


@dataclass
class AssistantResponse:
    """Structured response from the offline shop assistant."""
    text: str
    suggested_followups: list[str]


class ShopOwnerAssistant:
    """Safe, read-only offline natural language assistant for grocery store owners."""

    def __init__(self, db_manager: DatabaseManager) -> None:
        self.db_manager = db_manager
        self.analytics_service = SalesAnalyticsService(db_manager)
        self.forecasting_service = DemandForecastingService(db_manager)

    def ask(self, user_query: str) -> AssistantResponse:
        """Parse natural language query and formulate a rich, helpful conversational response."""
        q = user_query.strip().lower()

        if not q:
            return AssistantResponse(
                text="Hello! I am your **Smart Grocery AI Assistant**. How can I help you manage your store today?",
                suggested_followups=["Today's Sales", "Low Stock Items", "What should I reorder?", "Top 5 Products"],
            )

        # 1. Help / Capabilities
        if any(w in q for w in ["help", "what can you do", "commands", "who are you"]):
            return self._handle_help()

        # 2. Sales & Revenue Inquiries
        if any(w in q for w in ["today's sale", "today sales", "sold today", "revenue today", "how much did we sell today", "turnover today"]):
            return self._handle_sales_today()

        if any(w in q for w in ["yesterday's sale", "yesterday sales", "sold yesterday", "revenue yesterday"]):
            return self._handle_sales_yesterday()

        if any(w in q for w in ["this week", "last 7 days", "week's sale", "weekly sales"]):
            return self._handle_sales_week()

        if any(w in q for w in ["this month", "month's sale", "monthly sales", "sales this month"]):
            return self._handle_sales_month()

        # 3. Stock & Inventory Inquiries
        if any(w in q for w in ["out of stock", "no stock", "stockout", "zero stock"]):
            return self._handle_out_of_stock()

        if any(w in q for w in ["low stock", "running low", "low inventory", "shortage"]):
            return self._handle_low_stock()

        if any(w in q for w in ["inventory value", "stock value", "valuation", "total stock", "how much stock"]):
            return self._handle_stock_valuation()

        # Specific product stock inquiry: "stock of rice", "how much milk do we have", "check stock basmati"
        prod_stock_match = self._match_specific_product_query(q)
        if prod_stock_match:
            return self._handle_product_stock_lookup(prod_stock_match)

        # 4. Replenishment & Reordering Advice
        if any(w in q for w in ["reorder", "restock", "what should i order", "replenish", "procurement", "purchase advice"]):
            return self._handle_reorder_advice()

        # 5. Best Sellers & Product Velocity
        if any(w in q for w in ["top selling", "best seller", "top product", "highest selling", "most popular"]):
            return self._handle_top_products()

        if any(w in q for w in ["top category", "best category", "category revenue", "which category"]):
            return self._handle_top_categories()

        # 6. Peak Customer Rush Hours
        if any(w in q for w in ["peak hour", "busiest hour", "rush hour", "customer traffic", "when are we busy"]):
            return self._handle_peak_hours()

        # Fallback / General Search
        return self._handle_fallback(q)

    # ----------------------------------------------------------------------
    # Handler Implementations
    # ----------------------------------------------------------------------
    def _get_currency(self) -> str:
        with self.db_manager.read_only() as conn:
            return get_setting(conn, "currency_symbol", "₹")

    def _handle_help(self) -> AssistantResponse:
        currency = self._get_currency()
        text = (
            "🤖 **Smart Grocery AI Assistant Capabilities**\n\n"
            "I operate completely offline on your local computer to analyze your retail data in real time. "
            "You can ask me questions like:\n\n"
            "• **Sales & Turnover**: *'How much did we sell today?'*, *'Yesterday's revenue'*, *'Weekly sales'*\n"
            "• **Stock & Alerts**: *'Which items are running low?'*, *'Show out of stock products'*, *'What is our total stock valuation?'*\n"
            "• **Product Stock Lookup**: *'Stock of Basmati Rice'*, *'How much milk do we have?'*\n"
            "• **Smart Replenishment**: *'What should I reorder today?'*, *'How much capital do I need for restock?'*\n"
            "• **Store Analytics**: *'What are our top 5 products?'*, *'When is the store busiest?'*\n\n"
            "💡 *Tip: All AI replenishment suggestions require your explicit human approval in the Smart Replenishment Advisor tab before changing inventory.*"
        )
        return AssistantResponse(
            text=text,
            suggested_followups=["Today's Sales", "What should I reorder?", "Low Stock Items", "Top 5 Products"],
        )

    def _handle_sales_today(self) -> AssistantResponse:
        today_str = date.today().strftime("%Y-%m-%d")
        summary = self.analytics_service.get_turnover_summary(today_str, today_str)
        currency = self._get_currency()

        if summary.total_orders == 0:
            text = (
                f"📊 **Today's Sales Summary ({today_str})**\n\n"
                f"No completed checkout transactions have been recorded today yet.\n\n"
                f"• **Revenue**: {currency} 0.00\n"
                f"• **Orders**: 0 Bills\n"
                f"• Ready for billing at the Point of Sale tab!"
            )
        else:
            text = (
                f"📊 **Today's Sales Performance ({today_str})**\n\n"
                f"• **Net Turnover**: **{currency} {summary.net_revenue:,.2f}**\n"
                f"• **Completed Orders**: **{summary.total_orders} Bills**\n"
                f"• **Average Basket Size**: **{currency} {summary.average_order_value:,.2f}**\n"
                f"• **Total Units Sold**: {summary.total_items_sold:,.2f} units\n"
                f"• **Estimated Gross Profit**: **{currency} {summary.gross_profit:,.2f}** ({summary.gross_profit_margin_pct}% margin)\n"
                f"• **Discounts Given**: {currency} {summary.total_discount:,.2f}"
            )

        return AssistantResponse(
            text=text,
            suggested_followups=["Yesterday's Sales", "Top 5 Products", "What should I reorder?", "Peak Customer Hours"],
        )

    def _handle_sales_yesterday(self) -> AssistantResponse:
        yest_str = (date.today() - timedelta(days=1)).strftime("%Y-%m-%d")
        summary = self.analytics_service.get_turnover_summary(yest_str, yest_str)
        currency = self._get_currency()

        text = (
            f"📅 **Yesterday's Sales Summary ({yest_str})**\n\n"
            f"• **Net Revenue**: **{currency} {summary.net_revenue:,.2f}**\n"
            f"• **Transactions**: **{summary.total_orders} Bills**\n"
            f"• **Average Ticket**: {currency} {summary.average_order_value:,.2f}\n"
            f"• **Gross Profit**: {currency} {summary.gross_profit:,.2f} ({summary.gross_profit_margin_pct}%)\n"
            f"• **Units Sold**: {summary.total_items_sold:,.2f} units"
        )
        return AssistantResponse(
            text=text,
            suggested_followups=["Today's Sales", "Weekly Sales Trend", "Top 5 Products"],
        )

    def _handle_sales_week(self) -> AssistantResponse:
        start, end = SalesAnalyticsService.get_date_range_bounds("last_7_days")
        summary = self.analytics_service.get_turnover_summary(start, end)
        currency = self._get_currency()

        text = (
            f"📈 **Last 7 Days Performance ({start} to {end})**\n\n"
            f"• **Total 7-Day Revenue**: **{currency} {summary.net_revenue:,.2f}**\n"
            f"• **Total Orders**: **{summary.total_orders} Bills**\n"
            f"• **Average Basket Size**: {currency} {summary.average_order_value:,.2f}\n"
            f"• **Estimated Profit**: **{currency} {summary.gross_profit:,.2f}** ({summary.gross_profit_margin_pct}%)\n"
            f"• **Promotional Discounts**: {currency} {summary.total_discount:,.2f}"
        )
        return AssistantResponse(
            text=text,
            suggested_followups=["Today's Sales", "Top 5 Products", "Which category sells the most?"],
        )

    def _handle_sales_month(self) -> AssistantResponse:
        start, end = SalesAnalyticsService.get_date_range_bounds("this_month")
        summary = self.analytics_service.get_turnover_summary(start, end)
        currency = self._get_currency()

        text = (
            f"🗓️ **Month-to-Date Performance ({start} to {end})**\n\n"
            f"• **Monthly Net Turnover**: **{currency} {summary.net_revenue:,.2f}**\n"
            f"• **Order Count**: **{summary.total_orders} Bills**\n"
            f"• **Total Units Sold**: {summary.total_items_sold:,.2f} units\n"
            f"• **Gross Margin**: **{currency} {summary.gross_profit:,.2f}** ({summary.gross_profit_margin_pct}%)"
        )
        return AssistantResponse(
            text=text,
            suggested_followups=["Today's Sales", "Top 5 Products", "Low Stock Items"],
        )

    def _handle_out_of_stock(self) -> AssistantResponse:
        forecasts = self.forecasting_service.get_all_forecasts(filter_risk="OUT_OF_STOCK")
        currency = self._get_currency()

        if not forecasts:
            text = "✅ **Great news!** There are currently **no out-of-stock items** in your active catalogue."
        else:
            text = f"🚨 **Out of Stock Alert ({len(forecasts)} Items)**\n\nThe following products have zero inventory:\n\n"
            for f in forecasts[:8]:
                text += f"• **{f.product_name}** ({f.category_name}) — Suggested Reorder: **{f.suggested_reorder_qty} {f.unit}** (Est. {currency} {f.estimated_reorder_cost:,.2f})\n"

            if len(forecasts) > 8:
                text += f"\n*...and {len(forecasts) - 8} more items. Check the Replenishment Advisor tab.*"

            text += "\n\n💡 *Switch to the **Smart Replenishment Advisor** tab to review and approve restocking.*"

        return AssistantResponse(
            text=text,
            suggested_followups=["What should I reorder?", "Low Stock Items", "Today's Sales"],
        )

    def _handle_low_stock(self) -> AssistantResponse:
        forecasts = self.forecasting_service.get_all_forecasts(filter_risk="actionable")
        currency = self._get_currency()

        if not forecasts:
            text = "✅ **Inventory Health is Optimal!** No products currently require urgent reordering."
        else:
            text = f"⚠️ **Low Stock & Replenishment Needed ({len(forecasts)} Products)**\n\n"
            for f in forecasts[:6]:
                days_txt = f"{f.days_of_stock_left:.1f} days left" if f.days_of_stock_left is not None else "Low buffer"
                text += (
                    f"• **{f.product_name}**: Stock is **{f.current_stock} {f.unit}** (Min: {f.min_stock}) — "
                    f"*{days_txt}* | Recommended Reorder: **{f.suggested_reorder_qty} {f.unit}**\n"
                )

            if len(forecasts) > 6:
                text += f"\n*...and {len(forecasts) - 6} more products needing restock.*"

            text += "\n\n👉 *Review and click **Review & Restock** on the Advisor tab to receive stock.*"

        return AssistantResponse(
            text=text,
            suggested_followups=["What should I reorder?", "Out of Stock Items", "Total Stock Value"],
        )

    def _handle_stock_valuation(self) -> AssistantResponse:
        currency = self._get_currency()
        with self.db_manager.read_only() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT 
                    COUNT(product_id) as total_products,
                    COALESCE(SUM(stock_quantity), 0.0) as total_units,
                    COALESCE(SUM(stock_quantity * CAST(purchase_price AS REAL)), 0.0) as cost_val,
                    COALESCE(SUM(stock_quantity * CAST(selling_price AS REAL)), 0.0) as retail_val
                FROM products
                WHERE is_active = 1;
                """
            )
            r = cur.fetchone()

        total_prods = int(r["total_products"])
        total_units = Decimal(str(round(r["total_units"], 2)))
        cost_val = Decimal(str(round(r["cost_val"], 2)))
        retail_val = Decimal(str(round(r["retail_val"], 2)))
        unrealized_profit = (retail_val - cost_val).quantize(Decimal("0.01"))

        text = (
            f"📦 **Store Inventory Valuation Snapshot**\n\n"
            f"• **Active Catalogue SKUs**: **{total_prods} products**\n"
            f"• **Total Physical Inventory**: **{total_units:,.2f} units**\n"
            f"• **Total Asset Cost Value (At Purchase)**: **{currency} {cost_val:,.2f}**\n"
            f"• **Total Potential Retail Value (At Selling Price)**: **{currency} {retail_val:,.2f}**\n"
            f"• **Potential Gross Margin in Stock**: **{currency} {unrealized_profit:,.2f}**"
        )
        return AssistantResponse(
            text=text,
            suggested_followups=["Low Stock Items", "What should I reorder?", "Today's Sales"],
        )

    def _match_specific_product_query(self, query: str) -> str | None:
        """Extract product name keywords from queries like 'stock of milk', 'how much rice'."""
        patterns = [
            r"stock of (.+)",
            r"how much (.+?) do we have",
            r"how many (.+?) in stock",
            r"check (.+?) stock",
            r"price of (.+)",
        ]
        for p in patterns:
            m = re.search(p, query)
            if m:
                term = m.group(1).strip()
                # Remove trailing question marks or punctuation
                term = re.sub(r"[?!.]+$", "", term).strip()
                if len(term) >= 2:
                    return term
        return None

    def _handle_product_stock_lookup(self, term: str) -> AssistantResponse:
        currency = self._get_currency()
        with self.db_manager.read_only() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT product_id, name, stock_quantity, min_stock, unit, purchase_price, selling_price
                FROM products
                WHERE is_active = 1 AND (name LIKE ? OR barcode = ?)
                LIMIT 5;
                """,
                (f"%{term}%", term),
            )
            rows = cur.fetchall()

        if not rows:
            return AssistantResponse(
                text=f"🔍 I searched the catalog for **'{term}'**, but could not find any matching active products. Would you like to check our low stock list instead?",
                suggested_followups=["Low Stock Items", "Today's Sales", "What can you do?"],
            )

        text = f"🔎 **Product Inventory Lookup for '{term}':**\n\n"
        for r in rows:
            stk = Decimal(str(round(r["stock_quantity"], 2)))
            min_stk = Decimal(str(round(r["min_stock"], 2)))
            status = "🔴 Out of Stock" if stk <= 0 else ("🟡 Low Stock" if stk <= min_stk else "🟢 Healthy")

            text += (
                f"• **{r['name']}**\n"
                f"   - Stock: **{stk} {r['unit']}** ({status}, Min: {min_stk})\n"
                f"   - Price: {currency} {r['selling_price']} (Cost: {currency} {r['purchase_price']})\n\n"
            )

        return AssistantResponse(
            text=text.strip(),
            suggested_followups=["What should I reorder?", "Low Stock Items", "Today's Sales"],
        )

    def _handle_reorder_advice(self) -> AssistantResponse:
        kpis = self.forecasting_service.get_forecasting_kpis()
        forecasts = self.forecasting_service.get_all_forecasts(filter_risk="actionable")
        currency = self._get_currency()

        if not forecasts:
            text = "✅ **All stock levels are optimal!** There are currently no items requiring urgent reordering."
        else:
            text = (
                f"🧠 **AI Replenishment Recommendations**\n\n"
                f"Based on historical sales velocity and supplier lead times, **{len(forecasts)} products** need reordering.\n"
                f"• **Estimated Total Reorder Budget**: **{currency} {kpis.total_reorder_investment:,.2f}**\n\n"
                f"**Top Priority Items:**\n"
            )
            for f in forecasts[:5]:
                text += f"• **{f.product_name}**: Order **{f.suggested_reorder_qty} {f.unit}** (Est. Cost: {currency} {f.estimated_reorder_cost:,.2f}) — *{f.ai_reasoning}*\n"

            text += (
                f"\n🔒 *Safety Protocol: To enact any replenishment, switch to the "
                f"**Smart Replenishment Advisor** tab and click **Review & Restock**.*"
            )

        return AssistantResponse(
            text=text,
            suggested_followups=["Low Stock Items", "Out of Stock Items", "Total Stock Value"],
        )

    def _handle_top_products(self) -> AssistantResponse:
        start, end = SalesAnalyticsService.get_date_range_bounds("last_30_days")
        top_prods = self.analytics_service.get_top_selling_products(start, end, limit=5, sort_by="revenue")
        currency = self._get_currency()

        if not top_prods:
            text = "ℹ️ No sales transactions recorded over the past 30 days to calculate top products."
        else:
            text = f"🏆 **Top 5 Best-Selling Products (Last 30 Days)**\n\n"
            for idx, p in enumerate(top_prods, start=1):
                text += (
                    f"{idx}. **{p.product_name}** ({p.category_name})\n"
                    f"   - Volume: **{p.quantity_sold} {p.unit}** | Revenue: **{currency} {p.gross_revenue:,.2f}** | Margin: **{p.margin_pct}%**\n"
                )

        return AssistantResponse(
            text=text,
            suggested_followups=["Which category sells the most?", "Today's Sales", "What should I reorder?"],
        )

    def _handle_top_categories(self) -> AssistantResponse:
        start, end = SalesAnalyticsService.get_date_range_bounds("last_30_days")
        cats = self.analytics_service.get_category_distribution(start, end)
        currency = self._get_currency()

        if not cats:
            text = "ℹ️ No category sales data available for the past 30 days."
        else:
            text = "🏷️ **Category Revenue Contribution (Last 30 Days)**\n\n"
            for idx, c in enumerate(cats[:5], start=1):
                text += f"{idx}. **{c.category_name}**: **{currency} {c.total_revenue:,.2f}** ({c.share_pct}% of total sales, {c.items_sold} units)\n"

        return AssistantResponse(
            text=text,
            suggested_followups=["Top 5 Products", "Today's Sales", "Low Stock Items"],
        )

    def _handle_peak_hours(self) -> AssistantResponse:
        start, end = SalesAnalyticsService.get_date_range_bounds("last_30_days")
        hours = self.analytics_service.get_hourly_distribution(start, end)
        currency = self._get_currency()

        retail_hours = [h for h in hours if 7 <= h.hour <= 23 and h.orders_count > 0]
        if not retail_hours:
            text = "⏰ Not enough hourly transaction history available yet to establish peak hours."
        else:
            busiest = max(retail_hours, key=lambda h: h.orders_count)
            text = (
                f"⏰ **Store Rush Hours & Customer Traffic**\n\n"
                f"• **Peak Shopping Hour**: **{busiest.label}** with **{busiest.orders_count} orders** and {currency} {busiest.total_revenue:,.2f} turnover.\n"
                f"• Suggest ensuring adequate billing counter staffing and replenished shelves before {busiest.label}."
            )

        return AssistantResponse(
            text=text,
            suggested_followups=["Today's Sales", "Top 5 Products", "What should I reorder?"],
        )

    def _handle_fallback(self, query: str) -> AssistantResponse:
        text = (
            f"🤔 I understood your query: *'{query}'*, but I don't have a direct metric matching that phrasing.\n\n"
            "Try clicking one of the suggested prompts below, or ask about:\n"
            "• Sales: *'Today's sales'*, *'Yesterday's revenue'*\n"
            "• Inventory: *'Low stock items'*, *'Stock of [item]'*\n"
            "• AI Advice: *'What should I reorder?'*, *'Top 5 products'*"
        )
        return AssistantResponse(
            text=text,
            suggested_followups=["Today's Sales", "Low Stock Items", "What should I reorder?", "Top 5 Products"],
        )
