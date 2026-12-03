"""Checkout and order creation service with duplicate prevention and stock locking."""

import secrets
from datetime import UTC, datetime
from urllib.parse import quote

from app.config import Settings
from app.core.exceptions import ValidationError
from app.models.order import (
    Order,
    OrderItem,
    OrderStatus,
    OrderStatusHistoryEntry,
    PaymentMethod,
    PaymentStatus,
)
from app.schemas.order import CheckoutSubmitRequest
from app.services.cart_service import CartService
from app.storage.json_store import JsonStore, generate_record_id
from app.storage.repositories.base import JsonRepository


class CheckoutService:
    """Handles checkout validation, idempotent order creation, and stock reservation."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.cart_service = CartService(settings)
        self.order_repo = JsonRepository(
            store=JsonStore(settings.data_path / "orders", "orders", filename="records.json"),
            model_cls=Order,
            id_prefix="ord",
        )

    def _generate_order_number(self) -> str:
        date_part = datetime.now(UTC).strftime("%Y%m%d")
        rand_part = secrets.token_hex(3).upper()
        return f"TGF-{date_part}-{rand_part}"

    def _find_by_idempotency_key(self, key: str) -> Order | None:
        for order in self.order_repo.list_all():
            if order.idempotency_key == key:
                return order
        return None

    def place_order(
        self,
        cart_token: str,
        payload: CheckoutSubmitRequest,
        *,
        customer_id: str | None = None,
    ) -> tuple[Order, bool]:
        """Create a persistent order from the server-side cart.

        Returns ``(order, is_duplicate)`` where ``is_duplicate=True`` means an
        existing order with the same ``idempotency_key`` was returned safely.
        """
        existing = self._find_by_idempotency_key(payload.idempotency_key)
        if existing is not None:
            return existing, True

        cart = self.cart_service.get_or_create_cart(cart_token, customer_id=customer_id)
        if not cart.items:
            raise ValidationError("Your shopping cart is empty.")

        # Atomically reserve/decrement stock for each item (rollback on failure)
        reserved: list[tuple[str, int]] = []
        max_prep = 15
        try:
            for item in cart.items:
                def _decrement(prod, qty=item.quantity):  # type: ignore[no-untyped-def]
                    if not prod.is_available or prod.stock_quantity < qty:
                        raise ValidationError(
                            f"Insufficient stock for '{prod.name}' "
                            f"(available: {prod.stock_quantity})."
                        )
                    return prod.model_copy(
                        update={"stock_quantity": prod.stock_quantity - qty}
                    )

                updated_prod = self.cart_service.catalog.product_repo.update(
                    item.product_id, _decrement
                )
                reserved.append((item.product_id, item.quantity))
                max_prep = max(max_prep, updated_prod.prep_time_minutes)
        except Exception:
            for pid, qty in reserved:
                self.cart_service.catalog.product_repo.update(
                    pid,
                    lambda p, q=qty: p.model_copy(update={"stock_quantity": p.stock_quantity + q}),
                )
            raise

        if cart.coupon_code:
            self.cart_service.catalog.increment_coupon_usage(cart.coupon_code)

        payment_status = PaymentStatus.UNPAID
        if (
            payload.payment_method == PaymentMethod.MANUAL_BANK_TRANSFER
            and payload.payment_reference
        ):
            payment_status = PaymentStatus.PENDING_VERIFICATION

        now = datetime.now(UTC)
        order = Order(
            id=generate_record_id("ord"),
            order_number=self._generate_order_number(),
            idempotency_key=payload.idempotency_key,
            customer_id=customer_id,
            customer_name=payload.full_name.strip(),
            customer_phone=payload.phone.strip(),
            customer_email=payload.email.strip().lower(),
            delivery_address=payload.delivery_address.strip(),
            city=payload.city.strip(),
            area=payload.area.strip(),
            delivery_instructions=payload.delivery_instructions,
            order_notes=payload.order_notes,
            items=[
                OrderItem(
                    product_id=i.product_id,
                    product_name=i.product_name,
                    quantity=i.quantity,
                    unit_price_pkr=i.unit_price_pkr,
                    line_total_pkr=i.line_total_pkr,
                )
                for i in cart.items
            ],
            coupon_code=cart.coupon_code,
            subtotal_pkr=cart.subtotal_pkr,
            discount_pkr=cart.discount_pkr,
            delivery_charge_pkr=cart.delivery_charge_pkr,
            tax_pkr=cart.tax_pkr,
            total_pkr=cart.total_pkr,
            payment_method=payload.payment_method,
            payment_status=payment_status,
            payment_reference=payload.payment_reference,
            order_status=OrderStatus.PENDING,
            estimated_prep_minutes=max_prep,
            status_history=[
                OrderStatusHistoryEntry(
                    status=OrderStatus.PENDING,
                    changed_by=customer_id or "guest",
                    note="Order placed via website checkout.",
                    timestamp=now,
                )
            ],
        )
        created = self.order_repo.create(order)
        from app.services.payment_service import PaymentService

        PaymentService(self.settings).get_or_create_for_order(created)
        self.cart_service.clear_cart(cart_token)
        return created, False

    def build_whatsapp_order_url(self, order: Order) -> str | None:
        """Generate a properly encoded WhatsApp order summary link if number is configured."""
        ws = self.cart_service.content.get_website_settings()
        raw_num = "".join(ch for ch in ws.whatsapp_number if ch.isdigit())
        if not raw_num:
            return None
        lines = [
            f"*THE GRAND FEAST — Order {order.order_number}*",
            f"Customer: {order.customer_name} ({order.customer_phone})",
            f"Address: {order.delivery_address}, {order.city}",
            "",
            "*Items:*",
            *[
                f"- {i.quantity}x {i.product_name} (PKR {i.line_total_pkr:,})"
                for i in order.items
            ],
            "",
            f"Total: *PKR {order.total_pkr:,}*",
            f"Payment: {order.payment_method.value.replace('_', ' ').title()}",
        ]
        return f"https://wa.me/{raw_num}?text={quote('\n'.join(lines))}"
