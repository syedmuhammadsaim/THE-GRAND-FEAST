"""Server-side JSON-persisted shopping cart service with authoritative price calculation."""

from app.config import Settings
from app.core.exceptions import ValidationError
from app.models.order import Cart, CartItem
from app.services.catalog_service import CatalogService
from app.services.content_service import ContentService
from app.storage.json_store import JsonStore, generate_record_id
from app.storage.repositories.base import JsonRepository


class CartService:
    """Manages shopping carts in data/orders/carts.json and recalculates all totals."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.catalog = CatalogService(settings)
        self.content = ContentService(settings)
        self.cart_repo = JsonRepository(
            store=JsonStore(settings.data_path / "orders", "carts", filename="carts.json"),
            model_cls=Cart,
            id_prefix="cart",
        )

    def _find_cart(self, cart_token: str) -> Cart | None:
        for cart in self.cart_repo.list_all():
            if cart.cart_token == cart_token:
                return cart
        return None

    def recalculate_cart(self, cart: Cart) -> Cart:
        """Recalculate all prices, coupon discounts, delivery charges, and taxes server-side."""
        ws = self.content.get_website_settings()
        valid_items: list[CartItem] = []

        for item in cart.items:
            product = self.catalog.product_repo.get_by_id(item.product_id)
            if product is None or not product.is_available or product.stock_quantity <= 0:
                continue
            qty = min(item.quantity, product.stock_quantity)
            unit_price = product.effective_price_pkr
            valid_items.append(
                CartItem(
                    product_id=product.id,
                    product_name=product.name,
                    quantity=qty,
                    unit_price_pkr=unit_price,
                    line_total_pkr=unit_price * qty,
                    image_url=product.image_url,
                )
            )

        subtotal = sum(i.line_total_pkr for i in valid_items)
        discount = 0
        coupon_code = cart.coupon_code

        if coupon_code and subtotal > 0:
            try:
                res = self.catalog.validate_coupon(coupon_code, subtotal)
                discount = res["discount_pkr"]
                coupon_code = res["code"]
            except ValidationError:
                coupon_code = None
                discount = 0
        elif subtotal == 0:
            coupon_code = None
            discount = 0

        after_discount = max(0, subtotal - discount)
        if subtotal == 0:
            delivery_charge = 0
        elif (
            ws.free_delivery_threshold_pkr > 0
            and after_discount >= ws.free_delivery_threshold_pkr
        ):
            delivery_charge = 0
        else:
            delivery_charge = ws.default_delivery_charge_pkr

        tax_pkr = int(round(after_discount * (ws.tax_rate_percent / 100.0)))
        total_pkr = after_discount + delivery_charge + tax_pkr

        return cart.model_copy(
            update={
                "items": valid_items,
                "coupon_code": coupon_code,
                "subtotal_pkr": subtotal,
                "discount_pkr": discount,
                "delivery_charge_pkr": delivery_charge,
                "tax_pkr": tax_pkr,
                "total_pkr": total_pkr,
            }
        )

    def get_or_create_cart(self, cart_token: str, customer_id: str | None = None) -> Cart:
        """Retrieve and recalculate an existing cart or create a new empty cart."""
        existing = self._find_cart(cart_token)
        if existing is None:
            cart = Cart(
                id=generate_record_id("cart"),
                cart_token=cart_token,
                customer_id=customer_id,
            )
            return self.cart_repo.create(cart)

        def _mutator(c: Cart) -> Cart:
            updated = self.recalculate_cart(c)
            if customer_id and updated.customer_id is None:
                updated = updated.model_copy(update={"customer_id": customer_id})
            return updated

        return self.cart_repo.update(existing.id, _mutator)

    def add_item(
        self,
        cart_token: str,
        product_id: str,
        quantity: int = 1,
        customer_id: str | None = None,
    ) -> Cart:
        """Add product to cart after verifying availability and stock."""
        product = self.catalog.product_repo.get_or_raise(product_id)
        if not product.is_available or product.stock_quantity <= 0:
            raise ValidationError(f"'{product.name}' is currently unavailable.")

        cart = self.get_or_create_cart(cart_token, customer_id=customer_id)

        def _mutator(c: Cart) -> Cart:
            items = list(c.items)
            found = False
            for idx, item in enumerate(items):
                if item.product_id == product.id:
                    new_qty = item.quantity + quantity
                    if new_qty > product.stock_quantity:
                        raise ValidationError(
                            f"Only {product.stock_quantity} units of '{product.name}' in stock."
                        )
                    items[idx] = item.model_copy(update={"quantity": new_qty})
                    found = True
                    break
            if not found:
                if quantity > product.stock_quantity:
                    raise ValidationError(
                        f"Only {product.stock_quantity} units of '{product.name}' in stock."
                    )
                items.append(
                    CartItem(
                        product_id=product.id,
                        product_name=product.name,
                        quantity=quantity,
                        unit_price_pkr=product.effective_price_pkr,
                        line_total_pkr=product.effective_price_pkr * quantity,
                        image_url=product.image_url,
                    )
                )
            return self.recalculate_cart(c.model_copy(update={"items": items}))

        return self.cart_repo.update(cart.id, _mutator)

    def update_quantity(
        self,
        cart_token: str,
        product_id: str,
        quantity: int,
        customer_id: str | None = None,
    ) -> Cart:
        """Update item quantity or remove if quantity is 0."""
        cart = self.get_or_create_cart(cart_token, customer_id=customer_id)
        if quantity > 0:
            product = self.catalog.product_repo.get_or_raise(product_id)
            if quantity > product.stock_quantity:
                raise ValidationError(
                    f"Only {product.stock_quantity} units of '{product.name}' in stock."
                )

        def _mutator(c: Cart) -> Cart:
            if quantity == 0:
                items = [i for i in c.items if i.product_id != product_id]
            else:
                items = [
                    i.model_copy(update={"quantity": quantity}) if i.product_id == product_id else i
                    for i in c.items
                ]
            return self.recalculate_cart(c.model_copy(update={"items": items}))

        return self.cart_repo.update(cart.id, _mutator)

    def apply_coupon(
        self, cart_token: str, code: str, customer_id: str | None = None
    ) -> Cart:
        """Validate coupon server-side and apply it to the cart."""
        cart = self.get_or_create_cart(cart_token, customer_id=customer_id)
        if not cart.items:
            raise ValidationError("Your cart is empty. Add items before applying a coupon.")
        self.catalog.validate_coupon(code, cart.subtotal_pkr)

        def _mutator(c: Cart) -> Cart:
            return self.recalculate_cart(c.model_copy(update={"coupon_code": code.strip().upper()}))

        return self.cart_repo.update(cart.id, _mutator)

    def remove_coupon(self, cart_token: str, customer_id: str | None = None) -> Cart:
        """Remove any applied coupon from the cart."""
        cart = self.get_or_create_cart(cart_token, customer_id=customer_id)
        return self.cart_repo.update(
            cart.id,
            lambda c: self.recalculate_cart(c.model_copy(update={"coupon_code": None})),
        )

    def clear_cart(self, cart_token: str) -> Cart:
        """Empty all items and coupon from the cart."""
        cart = self.get_or_create_cart(cart_token)
        return self.cart_repo.update(
            cart.id,
            lambda c: self.recalculate_cart(
                c.model_copy(update={"items": [], "coupon_code": None})
            ),
        )
