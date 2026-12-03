"""Notification history and delivery status domain models."""

from enum import StrEnum

from pydantic import Field

from app.storage.repositories.base import BaseEntity


class NotificationChannel(StrEnum):
    """Supported notification channels."""

    IN_APP = "in_app"
    EMAIL = "email"
    WHATSAPP = "whatsapp"


class NotificationDeliveryStatus(StrEnum):
    """Honest delivery status for notifications."""

    SENT = "sent"
    FAILED = "failed"
    NOT_CONFIGURED = "not_configured"


class NotificationRecord(BaseEntity):
    """Persisted notification log entry (data/notifications/records.json)."""

    recipient: str = Field(min_length=1, max_length=160)
    recipient_role: str = Field(default="customer", max_length=40)
    event_type: str = Field(min_length=2, max_length=80)
    channel: NotificationChannel
    subject: str = Field(min_length=1, max_length=160)
    message: str = Field(min_length=1, max_length=1500)
    delivery_status: NotificationDeliveryStatus
    error_detail: str | None = None
    is_read: bool = False
