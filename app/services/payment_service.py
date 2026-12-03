"""Payment provider service: COD, Manual Bank Transfer, Gateway webhooks, and refunds."""

import hashlib
import hmac
from datetime import UTC, datetime

from app.config import Settings
from app.core.exceptions import UnauthorizedError, ValidationError
from app.models.order import Order, PaymentMethod, PaymentStatus
from app.models.payment import PaymentTransaction, RefundRecord
from app.services.order_service import OrderService
from app.storage.json_store import JsonStore, generate_record_id
from app.storage.repositories.base import JsonRepository


class PaymentService:
    """Manages payment transactions, verifications, webhooks, and refunds in JSON storage."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.order_service = OrderService(settings)
        self.payment_repo = JsonRepository(
            store=JsonStore(settings.data_path / "payments", "payments", filename="records.json"),
            model_cls=PaymentTransaction,
            id_prefix="pay",
        )

    def get_or_create_for_order(self, order: Order) -> PaymentTransaction:
        """Return existing payment transaction for an order or create one."""
        for tx in self.payment_repo.list_all():
            if tx.order_id == order.id:
                return tx
        tx = PaymentTransaction(
            id=generate_record_id("pay"),
            order_id=order.id,
            order_number=order.order_number,
            customer_id=order.customer_id,
            amount_pkr=order.total_pkr,
            currency="PKR",
            method=order.payment_method,
            status=order.payment_status,
            provider=(
                self.settings.payment_provider or "awaiting_configuration"
                if order.payment_method == PaymentMethod.ONLINE_GATEWAY
                else "internal"
            ),
            reference=order.payment_reference,
        )
        return self.payment_repo.create(tx)

    def submit_bank_transfer(
        self, order_id: str, reference: str, notes: str | None = None
    ) -> PaymentTransaction:
        """Record customer bank transfer reference for admin verification."""
        order = self.order_service.get_order(order_id)
        if order.payment_method != PaymentMethod.MANUAL_BANK_TRANSFER:
            raise ValidationError("This order is not using Manual Bank Transfer.")

        tx = self.get_or_create_for_order(order)
        updated_tx = self.payment_repo.update(
            tx.id,
            {
                "reference": reference.strip(),
                "notes": notes.strip() if notes else tx.notes,
                "status": PaymentStatus.PENDING_VERIFICATION,
            },
        )
        self.order_service.order_repo.update(
            order.id,
            {
                "payment_reference": reference.strip(),
                "payment_status": PaymentStatus.PENDING_VERIFICATION,
            },
        )
        return updated_tx

    def verify_payment(
        self,
        payment_id: str,
        *,
        approved: bool,
        actor: str,
        notes: str | None = None,
    ) -> PaymentTransaction:
        """Admin verification for Manual Bank Transfer or COD collection."""
        tx = self.payment_repo.get_or_raise(payment_id)
        new_status = PaymentStatus.PAID if approved else PaymentStatus.FAILED
        now = datetime.now(UTC)

        updated_tx = self.payment_repo.update(
            tx.id,
            {
                "status": new_status,
                "verified_by": actor,
                "verified_at": now,
                "notes": notes.strip() if notes else tx.notes,
            },
        )
        self.order_service.order_repo.update(tx.order_id, {"payment_status": new_status})
        return updated_tx

    def initiate_online_gateway(self, order_id: str) -> dict:
        """Prepare online payment gateway session if merchant credentials are configured."""
        order = self.order_service.get_order(order_id)
        tx = self.get_or_create_for_order(order)

        if not self.settings.payment_provider or not self.settings.payment_secret_key:
            return {
                "configured": False,
                "status": "awaiting_configuration",
                "message": (
                    "Online payment gateway credentials are not configured. "
                    "Use Cash on Delivery or Manual Bank Transfer."
                ),
                "payment_id": tx.id,
                "order_number": order.order_number,
                "amount_pkr": order.total_pkr,
                "currency": "PKR",
            }

        return {
            "configured": True,
            "provider": self.settings.payment_provider,
            "status": "ready",
            "payment_id": tx.id,
            "order_number": order.order_number,
            "amount_pkr": order.total_pkr,
            "currency": "PKR",
        }

    def verify_webhook_signature(self, raw_body: bytes, provided_signature: str | None) -> bool:
        """Verify HMAC-SHA256 webhook signature using PAYMENT_WEBHOOK_SECRET."""
        secret = self.settings.payment_webhook_secret
        if not secret or not provided_signature:
            return False
        expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(provided_signature.strip(), expected)

    def handle_gateway_webhook(
        self,
        *,
        raw_body: bytes,
        signature: str | None,
        order_number: str,
        amount_pkr: int,
        currency: str,
        reference: str,
        event_status: str,
    ) -> PaymentTransaction:
        """Verify signed gateway webhook, amount, and currency before marking PAID."""
        if not self.verify_webhook_signature(raw_body, signature):
            raise UnauthorizedError("Invalid payment webhook signature.")

        order = self.order_service.get_by_order_number(order_number)
        if currency.upper() != "PKR":
            raise ValidationError("Currency mismatch: expected PKR.")
        if amount_pkr != order.total_pkr:
            raise ValidationError("Transaction amount mismatch.")

        tx = self.get_or_create_for_order(order)
        new_status = (
            PaymentStatus.PAID if event_status.lower() == "paid" else PaymentStatus.FAILED
        )
        updated_tx = self.payment_repo.update(
            tx.id,
            {
                "status": new_status,
                "reference": reference,
                "verified_by": f"webhook:{self.settings.payment_provider or 'gateway'}",
                "verified_at": datetime.now(UTC),
            },
        )
        self.order_service.order_repo.update(
            order.id,
            {"payment_status": new_status, "payment_reference": reference},
        )
        return updated_tx

    def record_refund(
        self, payment_id: str, amount_pkr: int, reason: str, *, actor: str
    ) -> PaymentTransaction:
        """Record a refund against a paid transaction."""
        tx = self.payment_repo.get_or_raise(payment_id)
        if tx.status != PaymentStatus.PAID:
            raise ValidationError("Only PAID transactions can be refunded.")
        if amount_pkr > tx.amount_pkr:
            raise ValidationError("Refund amount cannot exceed the original transaction amount.")

        refund = RefundRecord(
            amount_pkr=amount_pkr,
            reason=reason.strip(),
            processed_by=actor,
            processed_at=datetime.now(UTC),
        )
        updated_tx = self.payment_repo.update(
            tx.id, {"status": PaymentStatus.REFUNDED, "refund": refund}
        )
        self.order_service.order_repo.update(
            tx.order_id, {"payment_status": PaymentStatus.REFUNDED}
        )
        return updated_tx
