"""Admin dashboard statistics computed directly from persisted JSON records."""

from datetime import UTC, datetime

from app.config import Settings
from app.models.order import OrderStatus, PaymentStatus
from app.services.catalog_service import CatalogService
from app.services.content_service import ContentService
from app.services.customer_auth_service import CustomerAuthService
from app.services.order_service import OrderService
from app.services.payment_service import PaymentService


class AdminDashboardService:
    """Aggregates real-time metrics from JSON repositories."""

    def __init__(self, settings: Settings) -> None:
        self.orders = OrderService(settings)
        self.payments = PaymentService(settings)
        self.catalog = CatalogService(settings)
        self.content = ContentService(settings)
        self.customers = CustomerAuthService(settings)

    def get_summary(self) -> dict:
        """Compute live dashboard KPIs, payment summaries, recent orders, and low-stock items."""
        today = datetime.now(UTC).date()
        all_orders = self.orders.order_repo.list_all()
        all_products = self.catalog.product_repo.list_all()
        all_customers = self.customers.customer_repo.list_all()
        all_payments = self.payments.payment_repo.list_all()
        all_inquiries = self.content.inquiry_repo.list_all()

        non_cancelled = {OrderStatus.CANCELLED, OrderStatus.REFUNDED}
        today_orders = [o for o in all_orders if o.created_at.date() == today]

        total_revenue = sum(
            o.total_pkr for o in all_orders if o.order_status not in non_cancelled
        )
        today_revenue = sum(
            o.total_pkr for o in today_orders if o.order_status not in non_cancelled
        )

        low_stock = [
            {
                "id": p.id,
                "name": p.name,
                "stock_quantity": p.stock_quantity,
                "low_stock_threshold": p.low_stock_threshold,
            }
            for p in all_products
            if p.stock_quantity <= p.low_stock_threshold
        ]

        payment_summary = {
            status_val.value: sum(1 for tx in all_payments if tx.status == status_val)
            for status_val in PaymentStatus
        }

        recent_orders = sorted(all_orders, key=lambda o: o.created_at, reverse=True)[:8]
        recent_inquiries = sorted(all_inquiries, key=lambda i: i.created_at, reverse=True)[:5]

        return {
            "total_orders": len(all_orders),
            "today_orders": len(today_orders),
            "pending_orders": sum(1 for o in all_orders if o.order_status == OrderStatus.PENDING),
            "completed_orders": sum(
                1 for o in all_orders if o.order_status == OrderStatus.DELIVERED
            ),
            "cancelled_orders": sum(
                1 for o in all_orders if o.order_status == OrderStatus.CANCELLED
            ),
            "total_customers": len(all_customers),
            "total_products": len(all_products),
            "low_stock_count": len(low_stock),
            "low_stock_products": low_stock,
            "total_revenue_pkr": total_revenue,
            "today_revenue_pkr": today_revenue,
            "payment_summary": payment_summary,
            "recent_orders": [o.model_dump(mode="json") for o in recent_orders],
            "recent_inquiries": [i.model_dump(mode="json") for i in recent_inquiries],
        }
