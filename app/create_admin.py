"""Safe CLI helper to create an initial admin user for local development."""

import argparse
import getpass
import os
import sys

from sqlalchemy.orm import Session

from app.database import SessionLocal, init_db
from app.models.user import User, UserRole
from app.services.auth_service import UserAlreadyExistsError, create_user


def create_initial_admin(db: Session, *, username: str, password: str) -> User:
    """Validate inputs and create an administrator account."""
    cleaned_username = username.strip()
    if len(cleaned_username) < 3 or any(ch.isspace() for ch in cleaned_username):
        raise ValueError("Admin username must be at least 3 non-whitespace characters.")
    if len(password) < 8:
        raise ValueError("Admin password must be at least 8 characters long.")

    return create_user(
        db,
        username=cleaned_username,
        password=password,
        role=UserRole.ADMIN,
    )


def _prompt_credentials(cli_username: str | None) -> tuple[str, str]:
    """Read admin credentials from CLI args, env vars, or interactive prompt."""
    username = cli_username or os.environ.get("TEMPAUTH_ADMIN_USERNAME")
    if not username:
        username = input("Admin username: ")

    password = os.environ.get("TEMPAUTH_ADMIN_PASSWORD")
    if not password:
        password = getpass.getpass("Admin password (min 8 chars): ")
        confirm = getpass.getpass("Confirm admin password: ")
        if password != confirm:
            raise ValueError("Passwords do not match.")

    return username, password


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for creating an initial local admin account."""
    parser = argparse.ArgumentParser(
        description="Create an initial TempAuth administrator account for local development.",
    )
    parser.add_argument(
        "--username",
        help="Administrator username (or set TEMPAUTH_ADMIN_USERNAME).",
    )
    args = parser.parse_args(argv)

    init_db()

    try:
        username, password = _prompt_credentials(args.username)
        with SessionLocal() as db:
            user = create_initial_admin(db, username=username, password=password)
    except (ValueError, UserAlreadyExistsError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(f"Created admin user '{user.username}' (id={user.id}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
