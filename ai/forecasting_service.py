"""AI Demand Forecasting and Smart Replenishment Advisor for Smart Grocery.

Employs moving averages, scikit-learn linear trend regression, standard-deviation
safety stock calculations, lead-time reorder point (ROP) modeling, and stockout risk
classification to provide intelligent, human-in-the-loop inventory guidance.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import Enum
import math
from typing import Any

import numpy as np
from sklearn.linear_model import LinearRegression

from database.connection import DatabaseManager


class StockRiskLevel(str, Enum):
    """Categorical risk classification for inventory replenishment."""
    OUT_OF_STOCK = "OUT_OF_STOCK"
    CRITICAL = "CRITICAL"
    REORDER_NOW = "REORDER_NOW"
    OPTIMAL = "OPTIMAL"
    OVERSTOCKED = "OVERSTOCKED"


@dataclass
class DemandForecast:
    """Intelligent replenishment recommendation and demand analysis for a product."""
    product_id: int
    product_name: str
    category_name: str
    barcode: str
    unit: str
    current_stock: Decimal
    min_stock: Decimal
    purchase_price: Decimal
    selling_price: Decimal

    # Velocity and Statistical Trend
    avg_daily_sales: Decimal
    sales_trend_slope: float
    trend_direction: str  # "accelerating", "steady", "declining"
    daily_demand_std: float

    # Replenishment Metrics
    lead_time_days: int
    safety_stock: Decimal
    reorder_point: Decimal
    target_stock: Decimal
    days_of_stock_left: float | None
    suggested_reorder_qty: Decimal
    estimated_reorder_cost: Decimal

    # Classification & Actionable Insights
    risk_level: StockRiskLevel
    risk_badge_text: str
    risk_color: str
    ai_reasoning: str


@dataclass
class ForecastingSummary:
    """Executive overview of inventory health and replenishment requirements."""
    total_analyzed: int
    out_of_stock_count: int
    critical_count: int
    reorder_needed_count: int
    optimal_count: int
    overstocked_count: int
    total_reorder_investment: Decimal


class DemandForecastingService:
    """Predictive inventory intelligence service using scikit-learn and statistical models."""

    def __init__(self, db_manager: DatabaseManager) -> None:
        self.db_manager = db_manager

    def analyze_product_demand(
        self,
        product_id: int,
        lead_time_days: int = 3,
        review_period_days: int = 7,
        observation_days: int = 30,
        service_factor_z: float = 1.65,  # 95% cycle service level
    ) -> DemandForecast | None:
        """Calculate complete demand metrics, regression velocity, and safety stock for a single item."""
        with self.db_manager.read_only() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT 
                    p.product_id, p.name, p.barcode, p.purchase_price, p.selling_price,
                    p.unit, p.stock_quantity, p.min_stock, p.is_active,
                    COALESCE(c.name, 'General') as category_name
                FROM products p
                LEFT JOIN categories c ON p.category_id = c.category_id
                WHERE p.product_id = ?;
                """,
                (product_id,),
            )
            prod_row = cur.fetchone()
            if not prod_row:
                return None

            # Fetch daily sales quantities over observation window
            cur.execute(
                """
                SELECT 
                    date(s.created_at) as sale_date,
                    COALESCE(SUM(si.quantity), 0.0) as qty_sold
                FROM sale_items si
                JOIN sales s ON si.sale_id = s.sale_id
                WHERE si.product_id = ?
                  AND date(s.created_at) >= date('now', ? || ' days')
                GROUP BY date(s.created_at);
                """,
                (product_id, f"-{observation_days}"),
            )
            sales_by_date = {r["sale_date"]: float(r["qty_sold"]) for r in cur.fetchall()}

        # Build continuous daily time series for observation window
        end_date = date.today()
        start_date = end_date - timedelta(days=observation_days - 1)
        daily_series: list[float] = []

        curr = start_date
        while curr <= end_date:
            d_key = curr.strftime("%Y-%m-%d")
            daily_series.append(sales_by_date.get(d_key, 0.0))
            curr += timedelta(days=1)

        current_stock = Decimal(str(round(prod_row["stock_quantity"], 2)))
        min_stock = Decimal(str(round(prod_row["min_stock"], 2)))
        purchase_price = Decimal(str(prod_row["purchase_price"]))
        selling_price = Decimal(str(prod_row["selling_price"]))

        total_sold = sum(daily_series)
        days_count = len(daily_series)
        avg_daily = total_sold / days_count if days_count > 0 else 0.0
        avg_daily_dec = Decimal(str(round(avg_daily, 2)))

        std_dev = float(np.std(daily_series)) if len(daily_series) > 1 else 0.0

        # Scikit-learn Linear Regression trend analysis
        slope = 0.0
        trend_direction = "steady"
        if total_sold > 0 and len(daily_series) >= 5:
            X = np.arange(len(daily_series)).reshape(-1, 1)
            y = np.array(daily_series)
            reg = LinearRegression()
            reg.fit(X, y)
            slope = float(reg.coef_[0])

            if slope > 0.03:
                trend_direction = "accelerating"
            elif slope < -0.03:
                trend_direction = "declining"
            else:
                trend_direction = "steady"

        # Statistical Safety Stock calculation: SS = max(min_stock, Z * sigma_d * sqrt(LeadTime))
        calc_ss = service_factor_z * std_dev * math.sqrt(lead_time_days)
        # Ensure safety stock is at least the store's configured min_stock
        safety_stock_val = max(float(min_stock), math.ceil(calc_ss))
        safety_stock_dec = Decimal(str(round(safety_stock_val, 2)))

        # Reorder Point (ROP): Demand during lead time + Safety Stock
        lead_time_demand = avg_daily * lead_time_days
        rop_val = lead_time_demand + safety_stock_val
        rop_dec = Decimal(str(round(rop_val, 2)))

        # Order-Up-To Target Stock Level: ROP + (ADC * review_period)
        cycle_stock = avg_daily * review_period_days
        target_stock_val = max(rop_val + cycle_stock, float(min_stock) * 2.0, 5.0)
        target_stock_dec = Decimal(str(round(target_stock_val, 2)))

        # Days of Inventory Remaining
        if avg_daily > 0.0:
            days_left = float(current_stock) / avg_daily
        else:
            days_left = None

        # Suggested Reorder Quantity
        if current_stock <= rop_dec or current_stock <= 0:
            reorder_qty_val = max(0.0, target_stock_val - float(current_stock))
            # Round up to sensible whole unit or 0.5 step
            reorder_qty_val = math.ceil(reorder_qty_val)
        else:
            reorder_qty_val = 0.0

        suggested_reorder_qty = Decimal(str(round(reorder_qty_val, 2)))
        estimated_reorder_cost = (suggested_reorder_qty * purchase_price).quantize(Decimal("0.01"))

        # Risk Classification & Actionable Insights
        if current_stock <= Decimal("0.00"):
            risk_level = StockRiskLevel.OUT_OF_STOCK
            badge_text = "OUT OF STOCK"
            badge_color = "#DC2626"  # Red
            reasoning = (
                f"Item is completely out of stock! Lost revenue risk. "
                f"Suggest ordering {suggested_reorder_qty} {prod_row['unit']} immediately to restore target buffer."
            )
        elif days_left is not None and days_left < float(lead_time_days):
            risk_level = StockRiskLevel.CRITICAL
            badge_text = "CRITICAL RUNOUT"
            badge_color = "#EA580C"  # Orange/Dark Amber
            reasoning = (
                f"Stock will run out in ~{days_left:.1f} days, which is less than supplier lead time ({lead_time_days} days). "
                f"Daily consumption is {avg_daily_dec} {prod_row['unit']}/day ({trend_direction}). Expedite restock of {suggested_reorder_qty} {prod_row['unit']}."
            )
        elif current_stock <= rop_dec:
            risk_level = StockRiskLevel.REORDER_NOW
            badge_text = "REORDER NEEDED"
            badge_color = "#D97706"  # Amber
            days_str = f"~{days_left:.1f} days" if days_left is not None else "N/A"
            reasoning = (
                f"Inventory ({current_stock} {prod_row['unit']}) has breached Reorder Point ({rop_dec} {prod_row['unit']}). "
                f"Estimated runout in {days_str}. Order {suggested_reorder_qty} {prod_row['unit']}."
            )
        elif avg_daily > 0.0 and days_left is not None and days_left > 45.0:
            risk_level = StockRiskLevel.OVERSTOCKED
            badge_text = "OVERSTOCKED"
            badge_color = "#2563EB"  # Blue
            reasoning = (
                f"Current stock ({current_stock} {prod_row['unit']}) covers ~{days_left:.0f} days of sales. "
                f"Capital tied up in excess inventory. Avoid purchasing more."
            )
        else:
            risk_level = StockRiskLevel.OPTIMAL
            badge_text = "OPTIMAL"
            badge_color = "#059669"  # Green
            days_str = f"~{days_left:.1f} days" if days_left is not None else "Adequate"
            reasoning = (
                f"Stock level is healthy ({current_stock} {prod_row['unit']}, buffer covers {days_str}). "
                f"Consumption is {avg_daily_dec} {prod_row['unit']}/day with {trend_direction} demand."
            )

        return DemandForecast(
            product_id=prod_row["product_id"],
            product_name=prod_row["name"],
            category_name=prod_row["category_name"],
            barcode=prod_row["barcode"] or "",
            unit=prod_row["unit"],
            current_stock=current_stock,
            min_stock=min_stock,
            purchase_price=purchase_price,
            selling_price=selling_price,
            avg_daily_sales=avg_daily_dec,
            sales_trend_slope=slope,
            trend_direction=trend_direction,
            daily_demand_std=std_dev,
            lead_time_days=lead_time_days,
            safety_stock=safety_stock_dec,
            reorder_point=rop_dec,
            target_stock=target_stock_dec,
            days_of_stock_left=days_left,
            suggested_reorder_qty=suggested_reorder_qty,
            estimated_reorder_cost=estimated_reorder_cost,
            risk_level=risk_level,
            risk_badge_text=badge_text,
            risk_color=badge_color,
            ai_reasoning=reasoning,
        )

    def get_all_forecasts(
        self,
        lead_time_days: int = 3,
        filter_risk: str = "all",
        search_term: str = "",
    ) -> list[DemandForecast]:
        """Generate forecasts across all active catalogue products."""
        with self.db_manager.read_only() as conn:
            cur = conn.cursor()
            cur.execute("SELECT product_id FROM products WHERE is_active = 1 ORDER BY name ASC;")
            product_ids = [row["product_id"] for row in cur.fetchall()]

        forecasts: list[DemandForecast] = []
        for pid in product_ids:
            fc = self.analyze_product_demand(pid, lead_time_days=lead_time_days)
            if not fc:
                continue

            # Filter by search term
            if search_term:
                st = search_term.lower().strip()
                if st not in fc.product_name.lower() and st not in fc.barcode.lower() and st not in fc.category_name.lower():
                    continue

            # Filter by risk level
            if filter_risk != "all":
                if filter_risk == "actionable":
                    if fc.risk_level not in (StockRiskLevel.OUT_OF_STOCK, StockRiskLevel.CRITICAL, StockRiskLevel.REORDER_NOW):
                        continue
                elif fc.risk_level.value.lower() != filter_risk.lower():
                    continue

            forecasts.append(fc)

        # Sort priority: Out of stock first, then Critical, then Reorder, then Overstocked, then Optimal
        priority_map = {
            StockRiskLevel.OUT_OF_STOCK: 0,
            StockRiskLevel.CRITICAL: 1,
            StockRiskLevel.REORDER_NOW: 2,
            StockRiskLevel.OVERSTOCKED: 3,
            StockRiskLevel.OPTIMAL: 4,
        }
        forecasts.sort(key=lambda f: (priority_map.get(f.risk_level, 99), -float(f.estimated_reorder_cost)))
        return forecasts

    def get_forecasting_kpis(self, lead_time_days: int = 3) -> ForecastingSummary:
        """Compute aggregate inventory health metrics across all active catalog products."""
        forecasts = self.get_all_forecasts(lead_time_days=lead_time_days, filter_risk="all")

        out_count = sum(1 for f in forecasts if f.risk_level == StockRiskLevel.OUT_OF_STOCK)
        crit_count = sum(1 for f in forecasts if f.risk_level == StockRiskLevel.CRITICAL)
        reorder_count = sum(1 for f in forecasts if f.risk_level == StockRiskLevel.REORDER_NOW)
        opt_count = sum(1 for f in forecasts if f.risk_level == StockRiskLevel.OPTIMAL)
        over_count = sum(1 for f in forecasts if f.risk_level == StockRiskLevel.OVERSTOCKED)

        # Sum of reorder investments needed across action-required products
        total_inv = sum(
            (f.estimated_reorder_cost for f in forecasts if f.risk_level in (StockRiskLevel.OUT_OF_STOCK, StockRiskLevel.CRITICAL, StockRiskLevel.REORDER_NOW)),
            Decimal("0.00"),
        )

        return ForecastingSummary(
            total_analyzed=len(forecasts),
            out_of_stock_count=out_count,
            critical_count=crit_count,
            reorder_needed_count=reorder_count,
            optimal_count=opt_count,
            overstocked_count=over_count,
            total_reorder_investment=total_inv,
        )

    def get_forward_projection_data(
        self,
        product_id: int,
        days_ahead: int = 7,
        observation_days: int = 21,
    ) -> dict[str, Any]:
        """Generate historical daily sales and regression forward projection for charting."""
        with self.db_manager.read_only() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT 
                    date(s.created_at) as sale_date,
                    COALESCE(SUM(si.quantity), 0.0) as qty_sold
                FROM sale_items si
                JOIN sales s ON si.sale_id = s.sale_id
                WHERE si.product_id = ?
                  AND date(s.created_at) >= date('now', ? || ' days')
                GROUP BY date(s.created_at);
                """,
                (product_id, f"-{observation_days}"),
            )
            sales_by_date = {r["sale_date"]: float(r["qty_sold"]) for r in cur.fetchall()}

        end_date = date.today()
        start_date = end_date - timedelta(days=observation_days - 1)

        hist_dates: list[str] = []
        hist_values: list[float] = []

        curr = start_date
        while curr <= end_date:
            d_str = curr.strftime("%Y-%m-%d")
            hist_dates.append(d_str[5:])  # "MM-DD"
            hist_values.append(sales_by_date.get(d_str, 0.0))
            curr += timedelta(days=1)

        # Train regression model
        X_hist = np.arange(len(hist_values)).reshape(-1, 1)
        y_hist = np.array(hist_values)

        proj_dates: list[str] = []
        proj_values: list[float] = []

        if len(hist_values) > 0 and sum(hist_values) > 0:
            reg = LinearRegression()
            reg.fit(X_hist, y_hist)

            future_indices = np.arange(len(hist_values), len(hist_values) + days_ahead).reshape(-1, 1)
            future_preds = reg.predict(future_indices)

            f_curr = end_date + timedelta(days=1)
            for pred in future_preds:
                proj_dates.append(f_curr.strftime("%m-%d") + " (Est)")
                proj_values.append(max(0.0, float(pred)))
                f_curr += timedelta(days=1)
        else:
            f_curr = end_date + timedelta(days=1)
            for _ in range(days_ahead):
                proj_dates.append(f_curr.strftime("%m-%d") + " (Est)")
                proj_values.append(0.0)
                f_curr += timedelta(days=1)

        return {
            "hist_dates": hist_dates,
            "hist_values": hist_values,
            "proj_dates": proj_dates,
            "proj_values": proj_values,
        }
