"""Safe development seed script for TempAuth (Admin, User A, User B, and 2 sample documents)."""

import getpass
import os
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import SessionLocal, init_db
from app.models.document import Document
from app.models.permission import PermissionType
from app.models.user import User, UserRole
from app.services.auth_service import (
    create_user,
    get_user_by_username,
    grant_document_permission,
)
from app.services.document_service import create_document

SAMPLE_DOCUMENTS: tuple[tuple[str, str], ...] = (
    (
        "Synthetic Alpha Report",
        "Synthetic document Alpha for TempAuth temporal authorization research.",
    ),
    (
        "Synthetic Beta Specification",
        "Synthetic document Beta for TempAuth access control and revocation experiments.",
    ),
)


def _get_or_create_user(
    db: Session,
    *,
    username: str,
    password: str,
    role: UserRole,
) -> User:
    """Return an existing user or create a new one after validating password length."""
    existing = get_user_by_username(db, username)
    if existing is not None:
        return existing
    if len(password) < 8:
        raise ValueError(f"Password for '{username}' must be at least 8 characters long.")
    return create_user(db, username=username, password=password, role=role)


def _get_or_create_document(
    db: Session,
    *,
    title: str,
    content: str,
    owner_id: int,
) -> Document:
    """Return an existing sample document by title or create a new synthetic document."""
    stmt = select(Document).where(Document.title == title, Document.owner_id == owner_id)
    existing = db.execute(stmt).scalar_one_or_none()
    if existing is not None:
        return existing
    return create_document(db, title=title, content=content, owner_id=owner_id)


def seed_development_data(
    db: Session,
    *,
    admin_password: str,
    user_a_password: str,
    user_b_password: str,
) -> dict[str, object]:
    """Seed one admin, User A, User B, and two synthetic sample documents."""
    admin = _get_or_create_user(
        db,
        username="admin",
        password=admin_password,
        role=UserRole.ADMIN,
    )
    user_a = _get_or_create_user(
        db,
        username="user_a",
        password=user_a_password,
        role=UserRole.USER,
    )
    user_b = _get_or_create_user(
        db,
        username="user_b",
        password=user_b_password,
        role=UserRole.USER,
    )

    documents = [
        _get_or_create_document(
            db,
            title=title,
            content=content,
            owner_id=admin.id,
        )
        for title, content in SAMPLE_DOCUMENTS
    ]

    # Grant User A read permission on the first sample document; User B starts with none.
    grant_document_permission(
        db,
        user_id=user_a.id,
        document_id=str(documents[0].id),
        permission=PermissionType.READ,
    )

    return {
        "admin": admin,
        "user_a": user_a,
        "user_b": user_b,
        "documents": documents,
    }


def _read_password(env_var: str, prompt_label: str) -> str:
    """Read a password from an environment variable or prompt securely."""
    value = os.environ.get(env_var)
    if value:
        return value
    password = getpass.getpass(f"{prompt_label} (min 8 chars): ")
    confirm = getpass.getpass(f"Confirm {prompt_label}: ")
    if password != confirm:
        raise ValueError(f"Passwords for {prompt_label} do not match.")
    return password


def main() -> int:
    """CLI entrypoint for seeding local development data."""
    init_db()

    try:
        admin_password = _read_password("TEMPAUTH_ADMIN_PASSWORD", "Admin password")
        user_a_password = _read_password("TEMPAUTH_USER_A_PASSWORD", "User A password")
        user_b_password = _read_password("TEMPAUTH_USER_B_PASSWORD", "User B password")

        with SessionLocal() as db:
            result = seed_development_data(
                db,
                admin_password=admin_password,
                user_a_password=user_a_password,
                user_b_password=user_b_password,
            )
            docs: list[Document] = result["documents"]  # type: ignore[assignment]
            doc_ids = [doc.id for doc in docs]
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(
        "Seeded development data: admin, user_a, user_b, and "
        f"{len(doc_ids)} synthetic documents (ids: {doc_ids})."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
