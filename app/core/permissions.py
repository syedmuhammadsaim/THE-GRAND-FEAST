"""Role and permission definitions (expanded in Phase 4 and Phase 8)."""

from enum import StrEnum


class UserRole(StrEnum):
    """Supported platform roles."""

    CUSTOMER = "customer"
    DELIVERY_STAFF = "delivery_staff"
    KITCHEN_STAFF = "kitchen_staff"
    MANAGER = "manager"
    ADMIN = "admin"
    SUPER_ADMIN = "super_admin"
