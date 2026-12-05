"""Secure CLI script to create or update the initial Admin account."""

import argparse
import getpass
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.database import SessionLocal, init_db
from app.models.models import Admin, InstituteSettings
from app.security.auth import hash_password


def main() -> None:
    parser = argparse.ArgumentParser(description="Create an Admin user for BrightInfoTech.")
    parser.add_argument("--email", required=False, help="Admin email address")
    parser.add_argument("--name", default="BrightInfoTech Admin", help="Admin full name")
    parser.add_argument("--password", required=False, help="Admin password (prompts securely if omitted)")
    args = parser.parse_args()

    email = (args.email or os.environ.get("INITIAL_ADMIN_EMAIL") or input("Admin Email: ")).strip().lower()
    password = args.password or os.environ.get("INITIAL_ADMIN_PASSWORD") or getpass.getpass("Admin Password: ")
    if len(password) < 8:
        raise SystemExit("Error: Admin password must be at least 8 characters long.")

    init_db()
    db = SessionLocal()
    try:
        if not db.query(InstituteSettings).first():
            db.add(InstituteSettings())

        admin = db.query(Admin).filter(Admin.email == email).first()
        if admin:
            admin.full_name = args.name
            admin.password_hash = hash_password(password)
            admin.is_active = True
            print(f"Updated Admin account: {email}")
        else:
            db.add(
                Admin(
                    email=email,
                    full_name=args.name,
                    password_hash=hash_password(password),
                    is_active=True,
                )
            )
            print(f"Created Admin account: {email}")
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    main()
