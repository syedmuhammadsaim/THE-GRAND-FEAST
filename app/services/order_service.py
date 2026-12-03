"""Order lifecycle management, controlled status transitions, and invoice generation."""

from datetime import UTC, datetime

from app.config import Settings
from app.core.exceptions import ForbiddenError, NotFoundError, ValidationError
from app.models.catalog import Product
from app.models.order import Order, OrderStatus, OrderStatusHistoryEntry
from app.services.content_service import ContentService
from app.storage.json_store import JsonStore
from app.storage.registry import StorageManager
from app.storage.repositories.base import JsonRepository, PaginatedResult

ALLOWED_STATUS_TRANSITIONS: dict[OrderStatus, frozenset[OrderStatus]] = {
    OrderStatus.PENDING: frozenset({OrderStatus.CONFIRMED, OrderStatus.CANCELLED}),
    OrderStatus.CONFIRMED: frozenset({OrderStatus.PREPARING, OrderStatus.CANCELLED}),
    OrderStatus.PREPARING: frozenset({OrderStatus.READY_FOR_PICKUP, OrderStatus.CANCELLED}),
    OrderStatus.READY_FOR_PICKUP: frozenset(
        {OrderStatus.OUT_FOR_DELIVERY, OrderStatus.DELIVERED}
    ),
    OrderStatus.OUT_FOR_DELIVERY: frozenset({OrderStatus.DELIVERED}),
    OrderStatus.DELIVERED: frozenset({OrderStatus.REFUNDED}),
    OrderStatus.CANCELLED: frozenset({OrderStatus.REFUNDED}),
    OrderStatus.REFUNDED: frozenset(),
}


class OrderService:
    """Manages order queries, controlled status workflows, cancellations, and invoices."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        manager = StorageManager(settings.data_path)
        self.order_repo = JsonRepository(
            store=JsonStore(settings.data_path / "orders", "orders", filename="records.json"),
            model_cls=Order,
            id_prefix="ord",
        )
        self.product_repo = manager.get_repository("products", Product, id_prefix="prod")
        self.content = ContentService(settings)

    def get_order(self, order_id: str) -> Order:
        return self.order_repo.get_or_raise(order_id)

    def get_by_order_number(self, order_number: str) -> Order:
        target = order_number.strip().upper()
        for order in self.order_repo.list_all():
            if order.order_number.upper() == target:
                return order
        raise NotFoundError(f"Order '{order_number}' not found.")

    def list_orders(
        self,
        *,
        search: str | None = None,
        status_filter: OrderStatus | None = None,
        customer_id: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResult[Order]:
        def _predicate(o: Order) -> bool:
            if status_filter is not None and o.order_status != status_filter:
                return False
            if customer_id is not None and o.customer_id != customer_id:
                return False
            return True

        return self.order_repo.query(
            predicate=_predicate,
            search=search,
            search_fields=("order_number", "customer_name", "customer_phone", "customer_email"),
            sort_key=lambda o: o.created_at,
            descending=True,
            page=page,
            page_size=page_size,
        )

    def _restore_stock(self, order: Order) -> None:
        for item in order.items:
            if self.product_repo.get_by_id(item.product_id) is not None:
                self.product_repo.update(
                    item.product_id,
                    lambda p, qty=item.quantity: p.model_copy(
                        update={"stock_quantity": p.stock_quantity + qty}
                    ),
                )

    def transition_status(
        self,
        order_id: str,
        new_status: OrderStatus,
        *,
        actor: str,
        note: str = "",
    ) -> Order:
        """Transition an order along the allowed state machine."""
        current = self.get_order(order_id)
        if current.order_status == new_status:
            return current

        allowed = ALLOWED_STATUS_TRANSITIONS.get(current.order_status, frozenset())
        if new_status not in allowed:
            raise ValidationError(
                f"Cannot transition order from '{current.order_status.value}' "
                f"to '{new_status.value}'."
            )

        def _mutator(o: Order) -> Order:
            history = list(o.status_history)
            history.append(
                OrderStatusHistoryEntry(
                    status=new_status,
                    changed_by=actor,
                    note=note.strip(),
                    timestamp=datetime.now(UTC),
                )
            )
            return o.model_copy(update={"order_status": new_status, "status_history": history})

        updated = self.order_repo.update(order_id, _mutator)
        if new_status == OrderStatus.CANCELLED:
            self._restore_stock(updated)
        return updated

    def cancel_by_customer(
        self, order_id: str, customer_id: str, reason: str = "Cancelled by customer."
    ) -> Order:
        """Allow a customer to cancel their own Pending or Confirmed order."""
        order = self.get_order(order_id)
        if order.customer_id != customer_id:
            raise ForbiddenError("You can only cancel your own orders.")
        if order.order_status not in (OrderStatus.PENDING, OrderStatus.CONFIRMED):
            raise ValidationError(
                "Orders can only be cancelled while Pending or Confirmed."
            )
        return self.transition_status(
            order_id,
            OrderStatus.CANCELLED,
            actor=customer_id,
            note=reason,
        )

    def build_invoice_data(self, order: Order) -> dict:
        """Build structured invoice data for HTML print and PDF export."""
        ws = self.content.get_website_settings()
        return {
            "invoice_number": f"INV-{order.order_number}",
            "order": order,
            "restaurant": ws,
            "issued_at": order.created_at.strftime("%Y-%m-%d %H:%M UTC"),
        }
