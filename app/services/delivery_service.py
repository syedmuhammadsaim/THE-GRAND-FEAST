"""Delivery areas, rider assignment, and delivery workflow service."""

from app.config import Settings
from app.core.exceptions import ForbiddenError, ValidationError
from app.core.permissions import UserRole
from app.models.delivery import DeliveryArea
from app.models.order import Order, OrderStatus
from app.services.order_service import OrderService
from app.services.staff_auth_service import StaffAuthService
from app.storage.json_store import JsonStore, generate_record_id
from app.storage.repositories.base import JsonRepository

DELIVERY_ALLOWED_STATUSES = frozenset(
    {OrderStatus.OUT_FOR_DELIVERY, OrderStatus.DELIVERED}
)


class DeliveryService:
    """Manages delivery areas, rider assignments, and delivery completion."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.order_service = OrderService(settings)
        self.staff_service = StaffAuthService(settings)
        self.area_repo = JsonRepository(
            JsonStore(
                settings.data_path / "orders",
                "delivery_areas",
                filename="delivery_areas.json",
            ),
            DeliveryArea,
            id_prefix="area",
        )

    def create_area(
        self,
        *,
        name: str,
        city: str,
        delivery_charge_pkr: int,
        min_order_pkr: int = 0,
        estimated_minutes: int = 40,
        is_available: bool = True,
    ) -> DeliveryArea:
        return self.area_repo.create(
            DeliveryArea(
                id=generate_record_id("area"),
                name=name.strip(),
                city=city.strip(),
                delivery_charge_pkr=delivery_charge_pkr,
                min_order_pkr=min_order_pkr,
                estimated_minutes=estimated_minutes,
                is_available=is_available,
            )
        )

    def list_areas(self, *, available_only: bool = False) -> list[DeliveryArea]:
        areas = self.area_repo.list_all()
        if available_only:
            areas = [a for a in areas if a.is_available]
        areas.sort(key=lambda a: (a.city.lower(), a.name.lower()))
        return areas

    def delete_area(self, area_id: str) -> bool:
        return self.area_repo.delete(area_id)

    def assign_rider(self, order_id: str, rider_staff_id: str) -> Order:
        """Assign a delivery_staff member to an order."""
        rider = self.staff_service.staff_repo.get_or_raise(rider_staff_id)
        if rider.role != UserRole.DELIVERY_STAFF or not rider.is_active:
            raise ValidationError("Selected staff member is not an active delivery rider.")
        return self.order_service.order_repo.update(
            order_id, {"assigned_delivery_staff_id": rider.id}
        )

    @staticmethod
    def _to_rider_view(order: Order) -> dict:
        """Return delivery-focused view without unrelated financial/admin details."""
        return {
            "id": order.id,
            "order_number": order.order_number,
            "customer_name": order.customer_name,
            "customer_phone": order.customer_phone,
            "delivery_address": order.delivery_address,
            "area": order.area,
            "city": order.city,
            "delivery_instructions": order.delivery_instructions,
            "order_status": order.order_status.value,
            "payment_method": order.payment_method.value,
            "items": [
                {"product_name": i.product_name, "quantity": i.quantity}
                for i in order.items
            ],
            "created_at": order.created_at.isoformat(),
        }

    def list_assigned_active(self, rider_id: str) -> list[dict]:
        """List active assigned deliveries for a rider."""
        active_statuses = {OrderStatus.READY_FOR_PICKUP, OrderStatus.OUT_FOR_DELIVERY}
        orders = [
            o
            for o in self.order_service.order_repo.list_all()
            if o.assigned_delivery_staff_id == rider_id and o.order_status in active_statuses
        ]
        orders.sort(key=lambda o: o.created_at)
        return [self._to_rider_view(o) for o in orders]

    def list_rider_history(self, rider_id: str) -> list[dict]:
        """List completed deliveries for a rider."""
        orders = [
            o
            for o in self.order_service.order_repo.list_all()
            if o.assigned_delivery_staff_id == rider_id
            and o.order_status == OrderStatus.DELIVERED
        ]
        orders.sort(key=lambda o: o.updated_at, reverse=True)
        return [self._to_rider_view(o) for o in orders]

    def update_delivery_status(
        self, order_id: str, new_status: OrderStatus, *, actor_id: str, actor_role: UserRole
    ) -> dict:
        """Advance an assigned order to OUT_FOR_DELIVERY or DELIVERED."""
        if new_status not in DELIVERY_ALLOWED_STATUSES:
            raise ValidationError(
                f"Delivery cannot set order status to '{new_status.value}'."
            )
        order = self.order_service.get_order(order_id)
        if (
            actor_role == UserRole.DELIVERY_STAFF
            and order.assigned_delivery_staff_id != actor_id
        ):
            raise ForbiddenError("You can only update orders assigned to you.")
        updated = self.order_service.transition_status(
            order_id, new_status, actor=actor_id, note="Updated by Delivery Staff"
        )
        return self._to_rider_view(updated)
