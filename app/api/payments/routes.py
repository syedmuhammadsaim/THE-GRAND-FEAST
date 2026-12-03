"""Payment endpoints: Bank transfer submission, gateway initiation, webhooks, verification."""

import json

from fastapi import APIRouter, Depends, Header, Request

from app.core.exceptions import ValidationError
from app.core.permissions import UserRole
from app.dependencies import get_payment_service, require_staff_roles
from app.models.staff import StaffUser
from app.schemas.payment import (
    BankTransferSubmitRequest,
    PaymentRefundRequest,
    PaymentVerifyRequest,
)
from app.services.payment_service import PaymentService

router = APIRouter(prefix="/api/payments", tags=["Payments"])

ADMIN_ROLES = (UserRole.SUPER_ADMIN, UserRole.ADMIN, UserRole.MANAGER)


@router.get("")
async def list_payments(
    _staff: StaffUser = Depends(require_staff_roles(*ADMIN_ROLES)),
    payment_service: PaymentService = Depends(get_payment_service),
) -> dict:
    """List all payment transactions for admin review."""
    items = payment_service.payment_repo.list_all()
    items.sort(key=lambda p: p.created_at, reverse=True)
    return {"success": True, "items": [p.model_dump(mode="json") for p in items]}


@router.post("/orders/{order_id}/bank-transfer")
async def submit_bank_transfer(
    order_id: str,
    payload: BankTransferSubmitRequest,
    payment_service: PaymentService = Depends(get_payment_service),
) -> dict:
    """Submit a manual bank transfer reference for admin verification."""
    tx = payment_service.submit_bank_transfer(order_id, payload.reference, payload.notes)
    return {"success": True, "payment": tx.model_dump(mode="json")}


@router.post("/orders/{order_id}/gateway/initiate")
async def initiate_gateway_payment(
    order_id: str,
    payment_service: PaymentService = Depends(get_payment_service),
) -> dict:
    """Initiate an online gateway session or report awaiting_configuration honestly."""
    result = payment_service.initiate_online_gateway(order_id)
    return {"success": True, **result}


@router.post("/webhook")
async def payment_webhook(
    request: Request,
    x_signature: str | None = Header(default=None),
    payment_service: PaymentService = Depends(get_payment_service),
) -> dict:
    """Handle signed payment gateway webhook notifications."""
    raw_body = await request.body()
    try:
        data = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValidationError("Invalid JSON webhook payload.") from exc

    tx = payment_service.handle_gateway_webhook(
        raw_body=raw_body,
        signature=x_signature,
        order_number=str(data.get("order_number", "")),
        amount_pkr=int(data.get("amount_pkr", 0)),
        currency=str(data.get("currency", "")),
        reference=str(data.get("reference", "")),
        event_status=str(data.get("status", "")),
    )
    return {"success": True, "payment": tx.model_dump(mode="json")}


@router.patch("/{payment_id}/verify")
async def verify_payment(
    payment_id: str,
    payload: PaymentVerifyRequest,
    staff: StaffUser = Depends(require_staff_roles(*ADMIN_ROLES)),
    payment_service: PaymentService = Depends(get_payment_service),
) -> dict:
    """Verify or reject a manual bank transfer or COD payment."""
    tx = payment_service.verify_payment(
        payment_id, approved=payload.approved, actor=staff.id, notes=payload.notes
    )
    return {"success": True, "payment": tx.model_dump(mode="json")}


@router.post("/{payment_id}/refund")
async def refund_payment(
    payment_id: str,
    payload: PaymentRefundRequest,
    staff: StaffUser = Depends(require_staff_roles(UserRole.SUPER_ADMIN, UserRole.ADMIN)),
    payment_service: PaymentService = Depends(get_payment_service),
) -> dict:
    """Record a refund for a paid transaction."""
    tx = payment_service.record_refund(
        payment_id, payload.amount_pkr, payload.reason, actor=staff.id
    )
    return {"success": True, "payment": tx.model_dump(mode="json")}
