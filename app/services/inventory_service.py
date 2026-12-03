"""Inventory management service with atomic stock adjustments and low-stock alerts."""

from app.config import Settings
from app.core.exceptions import ValidationError
from app.models.catalog import Product
from app.models.inventory import IngredientItem, StockAdjustment
from app.storage.json_store import JsonStore, generate_record_id
from app.storage.registry import StorageManager
from app.storage.repositories.base import JsonRepository, PaginatedResult


class InventoryService:
    """Manages product stock adjustments, ingredients, and low-stock alerts."""

    def __init__(self, settings: Settings) -> None:
        manager = StorageManager(settings.data_path)
        self.product_repo = manager.get_repository("products", Product, id_prefix="prod")
        self.adjustment_repo = manager.get_repository(
            "inventory", StockAdjustment, id_prefix="adj"
        )
        self.ingredient_repo = JsonRepository(
            JsonStore(settings.data_path / "inventory", "ingredients", filename="ingredients.json"),
            IngredientItem,
            id_prefix="ing",
        )

    def adjust_product_stock(
        self,
        product_id: str,
        delta: int,
        reason: str,
        *,
        actor: str,
    ) -> tuple[Product, StockAdjustment]:
        """Atomically adjust product stock and record an adjustment audit entry."""
        prev_qty_holder: dict[str, int] = {}

        def _mutator(product: Product) -> Product:
            new_qty = product.stock_quantity + delta
            if new_qty < 0:
                raise ValidationError(
                    f"Stock cannot go below 0 (current: {product.stock_quantity}, delta: {delta})."
                )
            prev_qty_holder["prev"] = product.stock_quantity
            return product.model_copy(update={"stock_quantity": new_qty})

        updated_product = self.product_repo.update(product_id, _mutator)
        adjustment = self.adjustment_repo.create(
            StockAdjustment(
                id=generate_record_id("adj"),
                product_id=updated_product.id,
                product_name=updated_product.name,
                delta=delta,
                previous_quantity=prev_qty_holder["prev"],
                new_quantity=updated_product.stock_quantity,
                reason=reason.strip(),
                adjusted_by=actor,
            )
        )
        return updated_product, adjustment

    def list_adjustments(
        self, *, product_id: str | None = None, page: int = 1, page_size: int = 30
    ) -> PaginatedResult[StockAdjustment]:
        def _pred(a: StockAdjustment) -> bool:
            return product_id is None or a.product_id == product_id

        return self.adjustment_repo.query(
            predicate=_pred,
            sort_key=lambda a: a.created_at,
            descending=True,
            page=page,
            page_size=page_size,
        )

    def get_low_stock_alerts(self) -> dict:
        """Return all products and ingredients at or below their low-stock thresholds."""
        low_products = [
            {
                "id": p.id,
                "name": p.name,
                "stock_quantity": p.stock_quantity,
                "low_stock_threshold": p.low_stock_threshold,
            }
            for p in self.product_repo.list_all()
            if p.stock_quantity <= p.low_stock_threshold
        ]
        low_ingredients = [
            i.model_dump(mode="json")
            for i in self.ingredient_repo.list_all()
            if i.quantity <= i.low_stock_threshold
        ]
        return {"products": low_products, "ingredients": low_ingredients}

    def create_ingredient(
        self, name: str, unit: str, quantity: float, low_stock_threshold: float
    ) -> IngredientItem:
        return self.ingredient_repo.create(
            IngredientItem(
                id=generate_record_id("ing"),
                name=name.strip(),
                unit=unit.strip(),
                quantity=quantity,
                low_stock_threshold=low_stock_threshold,
            )
        )

    def list_ingredients(self) -> list[IngredientItem]:
        return self.ingredient_repo.list_all()

    def adjust_ingredient(self, ingredient_id: str, delta: float) -> IngredientItem:
        def _mutator(ing: IngredientItem) -> IngredientItem:
            new_qty = round(ing.quantity + delta, 3)
            if new_qty < 0:
                raise ValidationError("Ingredient quantity cannot go below 0.")
            return ing.model_copy(update={"quantity": new_qty})

        return self.ingredient_repo.update(ingredient_id, _mutator)
