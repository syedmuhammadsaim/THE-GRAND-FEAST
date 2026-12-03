"""Inventory stock adjustment and ingredient tracking models."""

from pydantic import Field

from app.storage.repositories.base import BaseEntity


class StockAdjustment(BaseEntity):
    """Audit record for product stock level adjustments (data/inventory/records.json)."""

    product_id: str
    product_name: str
    delta: int
    previous_quantity: int
    new_quantity: int
    reason: str = Field(min_length=2, max_length=250)
    adjusted_by: str


class IngredientItem(BaseEntity):
    """Kitchen ingredient inventory record (data/inventory/ingredients.json)."""

    name: str = Field(min_length=2, max_length=100)
    unit: str = Field(default="kg", max_length=20)
    quantity: float = Field(default=0.0, ge=0.0)
    low_stock_threshold: float = Field(default=5.0, ge=0.0)
