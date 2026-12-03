"""Pydantic v2 request and response schemas for customer authentication & profile."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.customer import CustomerAddress


def _normalize_email(value: str) -> str:
    cleaned = value.strip().lower()
    if "@" not in cleaned or "." not in cleaned.split("@", 1)[-1]:
        raise ValueError("Please provide a valid email address.")
    return cleaned


class CustomerRegisterRequest(BaseModel):
    """Customer registration payload."""

    full_name: str = Field(min_length=2, max_length=100)
    email: str = Field(min_length=5, max_length=160)
    phone: str = Field(min_length=7, max_length=25)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        return _normalize_email(v)


class CustomerLoginRequest(BaseModel):
    """Customer login payload."""

    email: str = Field(min_length=5, max_length=160)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        return _normalize_email(v)


class CustomerProfileUpdateRequest(BaseModel):
    """Customer profile update payload."""

    full_name: str = Field(min_length=2, max_length=100)
    phone: str = Field(min_length=7, max_length=25)


class ChangePasswordRequest(BaseModel):
    """Authenticated password change payload."""

    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class ForgotPasswordRequest(BaseModel):
    """Forgot password request payload."""

    email: str = Field(min_length=5, max_length=160)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        return _normalize_email(v)


class ResetPasswordRequest(BaseModel):
    """Password reset completion payload."""

    token: str = Field(min_length=10, max_length=256)
    new_password: str = Field(min_length=8, max_length=128)


class AddressCreateRequest(BaseModel):
    """Create or update a delivery address."""

    label: str = Field(min_length=1, max_length=40)
    street_address: str = Field(min_length=5, max_length=250)
    area: str = Field(min_length=2, max_length=80)
    city: str = Field(min_length=2, max_length=60)
    delivery_notes: str | None = Field(default=None, max_length=250)
    is_default: bool = False


class CustomerPublic(BaseModel):
    """Safe customer representation excluding password_hash and internal secrets."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    full_name: str
    email: str
    phone: str
    role: str
    is_active: bool
    profile_image: str | None = None
    addresses: list[CustomerAddress] = Field(default_factory=list)
    created_at: datetime
