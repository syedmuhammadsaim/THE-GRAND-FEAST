"""Kitchen queue management and WebSocket live-update broadcaster."""

from fastapi import WebSocket

from app.config import Settings
from app.core.exceptions import ValidationError
from app.models.order import Order, OrderStatus
from app.services.order_service import OrderService

KITCHEN_ALLOWED_TARGET_STATUSES = frozenset(
    {OrderStatus.CONFIRMED, OrderStatus.PREPARING, OrderStatus.READY_FOR_PICKUP}
)


class KitchenConnectionManager:
    """Manages active WebSocket connections for the Kitchen Display System."""

    def __init__(self) -> None:
        self._connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self._connections.append(websocket)

    def disconnect(self, websocket: WebSocket) -> None:
        if websocket in self._connections:
            self._connections.remove(websocket)

    async def broadcast(self, payload: dict) -> None:
        stale: list[WebSocket] = []
        for ws in list(self._connections):
            try:
                await ws.send_json(payload)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self.disconnect(ws)


kitchen_ws_manager = KitchenConnectionManager()


class KitchenService:
    """Manages kitchen order queues, priority flags, and preparation workflow."""

    def __init__(self, settings: Settings) -> None:
        self.order_service = OrderService(settings)

    def get_kitchen_board(self) -> dict[str, list[dict]]:
        """Return active kitchen orders grouped by queue, priority-first then FIFO."""
        all_orders = self.order_service.order_repo.list_all()
        all_orders.sort(key=lambda o: (not o.is_priority, o.created_at))

        def _serialize(o: Order) -> dict:
            return {
                "id": o.id,
                "order_number": o.order_number,
                "order_status": o.order_status.value,
                "is_priority": o.is_priority,
                "estimated_prep_minutes": o.estimated_prep_minutes,
                "order_notes": o.order_notes,
                "delivery_instructions": o.delivery_instructions,
                "items": [i.model_dump(mode="json") for i in o.items],
                "created_at": o.created_at.isoformat(),
            }

        return {
            "new_orders": [
                _serialize(o) for o in all_orders if o.order_status == OrderStatus.PENDING
            ],
            "confirmed_orders": [
                _serialize(o) for o in all_orders if o.order_status == OrderStatus.CONFIRMED
            ],
            "preparing_orders": [
                _serialize(o) for o in all_orders if o.order_status == OrderStatus.PREPARING
            ],
            "ready_orders": [
                _serialize(o)
                for o in all_orders
                if o.order_status == OrderStatus.READY_FOR_PICKUP
            ],
        }

    def set_priority(self, order_id: str, is_priority: bool) -> Order:
        return self.order_service.order_repo.update(order_id, {"is_priority": is_priority})

    def update_kitchen_status(
        self, order_id: str, new_status: OrderStatus, *, actor: str
    ) -> Order:
        if new_status not in KITCHEN_ALLOWED_TARGET_STATUSES:
            raise ValidationError(
                f"Kitchen cannot set order status to '{new_status.value}'."
            )
        return self.order_service.transition_status(
            order_id, new_status, actor=actor, note="Updated from Kitchen Display"
        )
