"""Customer, session, address, and password-reset domain models."""

from datetime import datetime

from pydantic import BaseModel, Field

from app.core.permissions import UserRole
from app.storage.json_store import generate_record_id
from app.storage.repositories.base import BaseEntity


class CustomerAddress(BaseModel):
    """Saved customer delivery address."""

    id: str = Field(default_factory=lambda: generate_record_id("addr"))
    label: str = Field(min_length=1, max_length=40)
    street_address: str = Field(min_length=5, max_length=250)
    area: str = Field(min_length=2, max_length=80)
    city: str = Field(min_length=2, max_length=60)
    delivery_notes: str | None = Field(default=None, max_length=250)
    is_default: bool = False


class Customer(BaseEntity):
    """Customer account record persisted in JSON storage."""

    full_name: str = Field(min_length=2, max_length=100)
    email: str = Field(min_length=5, max_length=160)
    phone: str = Field(min_length=7, max_length=25)
    password_hash: str
    role: UserRole = UserRole.CUSTOMER
    is_active: bool = True
    profile_image: str | None = None
    addresses: list[CustomerAddress] = Field(default_factory=list)


class CustomerSession(BaseEntity):
    """Server-side customer session record (stores only hashed token)."""

    customer_id: str
    token_hash: str
    expires_at: datetime
    is_revoked: bool = False
    user_agent: str | None = None


class PasswordResetToken(BaseEntity):
    """Time-limited password reset token record (stores only hashed token)."""

    customer_id: str
    token_hash: str
    expires_at: datetime
    used: bool = False
