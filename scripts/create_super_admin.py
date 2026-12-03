"""CLI script to create the initial Super Admin account in JSON storage."""

import argparse
import getpass

from app.config import get_settings
from app.core.permissions import UserRole
from app.services.staff_auth_service import StaffAuthService


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Create a Super Admin account for THE GRAND FEAST."
    )
    parser.add_argument("--name", required=True, help="Full name of the Super Admin")
    parser.add_argument("--email", required=True, help="Email address for login")
    parser.add_argument("--password", help="Password (prompted securely if omitted)")
    args = parser.parse_args()

    password = args.password or getpass.getpass("Enter Super Admin password (min 8 chars): ")
    settings = get_settings()
    settings.ensure_directories()
    service = StaffAuthService(settings)
    staff = service.create_staff(
        full_name=args.name,
        email=args.email,
        password=password,
        role=UserRole.SUPER_ADMIN,
    )
    print(f"Super Admin created: {staff.email} (id={staff.id})")


if __name__ == "__main__":
    main()
