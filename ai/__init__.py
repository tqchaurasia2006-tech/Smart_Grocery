"""AI and predictive analytics layer for Smart Grocery.

Contains rule-based inventory suggestions, time-series demand forecasting,
and constrained shop-owner assistant capabilities.
"""

from ai.assistant_service import AssistantResponse, ShopOwnerAssistant
from ai.forecasting_service import (
    DemandForecast,
    DemandForecastingService,
    ForecastingSummary,
    StockRiskLevel,
)

__all__ = [
    "StockRiskLevel",
    "DemandForecast",
    "ForecastingSummary",
    "DemandForecastingService",
    "ShopOwnerAssistant",
    "AssistantResponse",
]
