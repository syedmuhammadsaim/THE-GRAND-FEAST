"""Business reporting, analytics, and CSV export service."""

import csv
import io
from collections import defaultdict
from datetime import UTC, datetime, timedelta

from app.config import Settings
from app.models.order import OrderStatus
from app.services.catalog_service import CatalogService
from app.services.customer_auth_service import CustomerAuthService
from app.services.inventory_service import InventoryService
from app.services.order_service import OrderService
from app.services.payment_service import PaymentService

EXCLUDED_REVENUE_STATUSES = frozenset({OrderStatus.CANCELLED, OrderStatus.REFUNDED})


def _safe_csv_cell(value: object) -> str:
    """Neutralize potential CSV formula injection when opening in spreadsheets."""
    text = str(value) if value is not None else ""
    if text.startswith(("=", "+", "-", "@")):
        return f"'{text}"
    return text


class ReportingService:
    """Computes sales, order, product, customer, payment, inventory, and coupon reports."""

    def __init__(self, settings: Settings) -> None:
        self.orders = OrderService(settings)
        self.payments = PaymentService(settings)
        self.catalog = CatalogService(settings)
        self.customers = CustomerAuthService(settings)
        self.inventory = InventoryService(settings)

    def sales_report(self, period: str = "daily") -> dict:
        """Aggregate sales by period: daily, weekly, monthly, or yearly."""
        now = datetime.now(UTC)
        if period == "weekly":
            since = now - timedelta(days=7)
        elif period == "monthly":
            since = now - timedelta(days=30)
        elif period == "yearly":
            since = now - timedelta(days=365)
        else:
            period = "daily"
            since = now.replace(hour=0, minute=0, second=0, microsecond=0)

        all_orders = self.orders.order_repo.list_all()
        in_window = [
            o
            for o in all_orders
            if o.created_at >= since and o.order_status not in EXCLUDED_REVENUE_STATUSES
        ]

        by_date: dict[str, dict[str, int]] = defaultdict(lambda: {"orders": 0, "revenue_pkr": 0})
        for o in in_window:
            key = o.created_at.strftime("%Y-%m" if period == "yearly" else "%Y-%m-%d")
            by_date[key]["orders"] += 1
            by_date[key]["revenue_pkr"] += o.total_pkr

        total_revenue = sum(o.total_pkr for o in in_window)
        order_count = len(in_window)
        avg_order = int(total_revenue / order_count) if order_count else 0

        timeline = [
            {"label": k, "orders": v["orders"], "revenue_pkr": v["revenue_pkr"]}
            for k, v in sorted(by_date.items())
        ]
        return {
            "period": period,
            "order_count": order_count,
            "total_revenue_pkr": total_revenue,
            "average_order_pkr": avg_order,
            "timeline": timeline,
        }

    def order_report(self) -> dict:
        all_orders = self.orders.order_repo.list_all()
        by_status = {s.value: 0 for s in OrderStatus}
        for o in all_orders:
            by_status[o.order_status.value] = by_status.get(o.order_status.value, 0) + 1
        return {"total_orders": len(all_orders), "by_status": by_status}

    def product_performance(self) -> list[dict]:
        all_orders = self.orders.order_repo.list_all()
        stats: dict[str, dict] = {}
        for o in all_orders:
            if o.order_status in EXCLUDED_REVENUE_STATUSES:
                continue
            for item in o.items:
                entry = stats.setdefault(
                    item.product_id,
                    {
                        "product_id": item.product_id,
                        "product_name": item.product_name,
                        "quantity_sold": 0,
                        "revenue_pkr": 0,
                    },
                )
                entry["quantity_sold"] += item.quantity
                entry["revenue_pkr"] += item.line_total_pkr
        ranked = list(stats.values())
        ranked.sort(key=lambda r: (r["revenue_pkr"], r["quantity_sold"]), reverse=True)
        return ranked

    def customer_report(self) -> list[dict]:
        all_orders = self.orders.order_repo.list_all()
        customers = {c.id: c for c in self.customers.customer_repo.list_all()}
        spend: dict[str, dict] = {}
        for o in all_orders:
            if o.order_status in EXCLUDED_REVENUE_STATUSES:
                continue
            key = o.customer_id or o.customer_email
            cust = customers.get(o.customer_id or "")
            entry = spend.setdefault(
                key,
                {
                    "customer_id": o.customer_id or "guest",
                    "full_name": cust.full_name if cust else o.customer_name,
                    "email": cust.email if cust else o.customer_email,
                    "orders_count": 0,
                    "total_spent_pkr": 0,
                },
            )
            entry["orders_count"] += 1
            entry["total_spent_pkr"] += o.total_pkr
        ranked = list(spend.values())
        ranked.sort(key=lambda r: r["total_spent_pkr"], reverse=True)
        return ranked

    def payment_report(self) -> dict:
        txs = self.payments.payment_repo.list_all()
        by_method: dict[str, dict[str, int]] = defaultdict(
            lambda: {"count": 0, "amount_pkr": 0}
        )
        by_status: dict[str, int] = defaultdict(int)
        for tx in txs:
            by_method[tx.method.value]["count"] += 1
            by_method[tx.method.value]["amount_pkr"] += tx.amount_pkr
            by_status[tx.status.value] += 1
        return {
            "total_transactions": len(txs),
            "by_method": dict(by_method),
            "by_status": dict(by_status),
        }

    def inventory_report(self) -> dict:
        products = self.catalog.product_repo.list_all()
        alerts = self.inventory.get_low_stock_alerts()
        return {
            "total_products": len(products),
            "low_stock_products_count": len(alerts["products"]),
            "low_stock_ingredients_count": len(alerts["ingredients"]),
            "products": [
                {
                    "id": p.id,
                    "name": p.name,
                    "category": p.category_name,
                    "stock_quantity": p.stock_quantity,
                    "low_stock_threshold": p.low_stock_threshold,
                }
                for p in products
            ],
        }

    def coupon_report(self) -> list[dict]:
        coupons = self.catalog.list_coupons()
        all_orders = self.orders.order_repo.list_all()
        discounts_by_code: dict[str, int] = defaultdict(int)
        for o in all_orders:
            if o.coupon_code and o.order_status not in EXCLUDED_REVENUE_STATUSES:
                discounts_by_code[o.coupon_code] += o.discount_pkr
        return [
            {
                "code": c.code,
                "discount_type": c.discount_type.value,
                "discount_value": c.discount_value,
                "used_count": c.used_count,
                "usage_limit": c.usage_limit,
                "total_discount_granted_pkr": discounts_by_code.get(c.code, 0),
                "is_active": c.is_active,
            }
            for c in coupons
        ]

    def export_csv(self, report_type: str) -> str:
        """Render a report as a formula-safe CSV string."""
        buf = io.StringIO()
        writer = csv.writer(buf)

        if report_type == "products":
            writer.writerow(["Product ID", "Product Name", "Quantity Sold", "Revenue (PKR)"])
            for row in self.product_performance():
                writer.writerow(
                    [_safe_csv_cell(row[k]) for k in (
                        "product_id", "product_name", "quantity_sold", "revenue_pkr"
                    )]
                )
        elif report_type == "customers":
            writer.writerow(["Customer ID", "Full Name", "Email", "Orders", "Total Spent (PKR)"])
            for row in self.customer_report():
                writer.writerow(
                    [_safe_csv_cell(row[k]) for k in (
                        "customer_id", "full_name", "email", "orders_count", "total_spent_pkr"
                    )]
                )
        elif report_type == "inventory":
            writer.writerow(["Product ID", "Name", "Category", "Stock", "Low Threshold"])
            for row in self.inventory_report()["products"]:
                writer.writerow(
                    [_safe_csv_cell(row[k]) for k in (
                        "id", "name", "category", "stock_quantity", "low_stock_threshold"
                    )]
                )
        elif report_type == "coupons":
            writer.writerow(["Code", "Type", "Value", "Used", "Limit", "Discount Granted (PKR)"])
            for row in self.coupon_report():
                writer.writerow(
                    [_safe_csv_cell(row[k]) for k in (
                        "code",
                        "discount_type",
                        "discount_value",
                        "used_count",
                        "usage_limit",
                        "total_discount_granted_pkr",
                    )]
                )
        else:
            # Default: orders CSV
            writer.writerow(
                ["Order Number", "Customer", "Phone", "Status", "Payment Status", "Total (PKR)"]
            )
            for o in self.orders.order_repo.list_all():
                writer.writerow(
                    [
                        _safe_csv_cell(o.order_number),
                        _safe_csv_cell(o.customer_name),
                        _safe_csv_cell(o.customer_phone),
                        _safe_csv_cell(o.order_status.value),
                        _safe_csv_cell(o.payment_status.value),
                        o.total_pkr,
                    ]
                )
        return buf.getvalue()
