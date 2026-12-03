"""Notification service with in-app persistence and honest SMTP email tracking."""

import logging
import smtplib
from email.message import EmailMessage

from app.config import Settings
from app.models.notification import (
    NotificationChannel,
    NotificationDeliveryStatus,
    NotificationRecord,
)
from app.storage.json_store import generate_record_id
from app.storage.registry import StorageManager
from app.storage.repositories.base import PaginatedResult

logger = logging.getLogger("the_grand_feast.notifications")


class NotificationService:
    """Dispatches and logs in-app and email notifications without faking delivery."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        manager = StorageManager(settings.data_path)
        self.repo = manager.get_repository(
            "notifications", NotificationRecord, id_prefix="ntf"
        )

    def send_in_app(
        self,
        *,
        recipient: str,
        recipient_role: str,
        event_type: str,
        subject: str,
        message: str,
    ) -> NotificationRecord:
        """Persist an in-app notification record."""
        return self.repo.create(
            NotificationRecord(
                id=generate_record_id("ntf"),
                recipient=recipient,
                recipient_role=recipient_role,
                event_type=event_type,
                channel=NotificationChannel.IN_APP,
                subject=subject,
                message=message,
                delivery_status=NotificationDeliveryStatus.SENT,
            )
        )

    def send_email(
        self,
        *,
        to_email: str,
        event_type: str,
        subject: str,
        message: str,
    ) -> NotificationRecord:
        """Send an email via SMTP when configured; otherwise record NOT_CONFIGURED."""
        if not self.settings.smtp_host or not self.settings.smtp_user:
            logger.info("SMTP not configured; skipping email to %s (%s)", to_email, event_type)
            return self.repo.create(
                NotificationRecord(
                    id=generate_record_id("ntf"),
                    recipient=to_email,
                    recipient_role="customer",
                    event_type=event_type,
                    channel=NotificationChannel.EMAIL,
                    subject=subject,
                    message=message,
                    delivery_status=NotificationDeliveryStatus.NOT_CONFIGURED,
                    error_detail="SMTP provider credentials are not configured.",
                )
            )

        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = self.settings.smtp_from_email or self.settings.smtp_user
        msg["To"] = to_email
        msg.set_content(message)

        status_val = NotificationDeliveryStatus.SENT
        err_detail: str | None = None
        try:
            with smtplib.SMTP(self.settings.smtp_host, self.settings.smtp_port, timeout=10) as srv:
                srv.starttls()
                if self.settings.smtp_password:
                    srv.login(self.settings.smtp_user, self.settings.smtp_password)
                srv.send_message(msg)
        except Exception as exc:
            status_val = NotificationDeliveryStatus.FAILED
            err_detail = str(exc)[:300]
            logger.warning("Email delivery failed for %s: %s", to_email, err_detail)

        return self.repo.create(
            NotificationRecord(
                id=generate_record_id("ntf"),
                recipient=to_email,
                recipient_role="customer",
                event_type=event_type,
                channel=NotificationChannel.EMAIL,
                subject=subject,
                message=message,
                delivery_status=status_val,
                error_detail=err_detail,
            )
        )

    def list_notifications(
        self,
        *,
        recipient: str | None = None,
        page: int = 1,
        page_size: int = 30,
    ) -> PaginatedResult[NotificationRecord]:
        def _pred(n: NotificationRecord) -> bool:
            return recipient is None or n.recipient == recipient

        return self.repo.query(
            predicate=_pred,
            sort_key=lambda n: n.created_at,
            descending=True,
            page=page,
            page_size=page_size,
        )

    def mark_read(self, notification_id: str) -> NotificationRecord:
        return self.repo.update(notification_id, {"is_read": True})
