"""Tests for Stage 3 user management, JWT authentication, and authorization."""

from collections.abc import Generator
from datetime import timedelta
from pathlib import Path

from fastapi import HTTPException
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.create_admin import create_initial_admin
from app.database import Base, get_db
from app.main import create_app
from app.models.permission import PermissionType
from app.models.user import UserRole
from app.security.dependencies import (
    ensure_document_permission,
    has_document_permission,
    is_admin,
    require_admin,
)
from app.security.hashing import hash_password, verify_password
from app.security.jwt import create_access_token
from app.services.auth_service import (
    UserAlreadyExistsError,
    create_user,
    get_user_by_username,
    grant_document_permission,
)


@pytest.fixture()
def db_session(tmp_path: Path) -> Generator[Session, None, None]:
    """Provide an isolated SQLite session per test."""
    db_file = tmp_path / "test_tempauth.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
    )
    testing_session_local = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    session = testing_session_local()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient wired to the isolated test database."""
    test_app = create_app()

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    test_app.dependency_overrides[get_db] = _override_get_db
    with TestClient(test_app) as test_client:
        yield test_client
    test_app.dependency_overrides.clear()


def test_password_hashing_never_stores_plaintext() -> None:
    """Passwords are salted/hashed and verified accurately."""
    raw = "S3cureResearchPass!"
    hashed = hash_password(raw)

    assert hashed != raw
    assert raw not in hashed
    assert verify_password(raw, hashed) is True
    assert verify_password("WrongPassword!", hashed) is False


def test_jwt_secret_loads_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """JWT signing secret is configurable via environment variables."""
    monkeypatch.setenv("SECRET_KEY", "env-secret-value-123")
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    env_settings = Settings(_env_file=None)
    assert env_settings.jwt_secret_key == "env-secret-value-123"

    monkeypatch.setenv("JWT_SECRET_KEY", "explicit-jwt-secret-456")
    override_settings = Settings(_env_file=None)
    assert override_settings.jwt_secret_key == "explicit-jwt-secret-456"


def test_register_login_and_me_flow(client: TestClient, db_session: Session) -> None:
    """Users (User A, User B) can register, login for a JWT, and call /auth/me."""
    reg_a = client.post(
        "/auth/register",
        json={"username": "user_a", "password": "UserAPass123!"},
    )
    assert reg_a.status_code == 201
    data_a = reg_a.json()
    assert data_a["username"] == "user_a"
    assert data_a["role"] == "user"
    assert data_a["is_active"] is True
    assert "hashed_password" not in data_a

    # Verify stored DB row does not contain plain-text password
    stored_a = get_user_by_username(db_session, "user_a")
    assert stored_a is not None
    assert stored_a.hashed_password != "UserAPass123!"

    # Duplicate registration is rejected
    dup_a = client.post(
        "/auth/register",
        json={"username": "user_a", "password": "AnotherPass123!"},
    )
    assert dup_a.status_code == 409

    # Login succeeds and returns JWT
    login_res = client.post(
        "/auth/login",
        json={"username": "user_a", "password": "UserAPass123!"},
    )
    assert login_res.status_code == 200
    token_payload = login_res.json()
    assert token_payload["token_type"] == "bearer"
    assert token_payload["expires_in"] > 0
    token = token_payload["access_token"]

    # Protected /auth/me succeeds with Bearer token
    me_res = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200
    assert me_res.json()["username"] == "user_a"
    assert me_res.json()["role"] == "user"


def test_login_and_me_reject_invalid_or_expired_credentials(
    client: TestClient,
    db_session: Session,
) -> None:
    """Invalid passwords, missing tokens, bad tokens, and expired tokens return 401."""
    user = create_user(db_session, username="user_b", password="UserBPass123!")

    bad_login = client.post(
        "/auth/login",
        json={"username": "user_b", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401

    no_token = client.get("/auth/me")
    assert no_token.status_code == 401

    bad_token = client.get("/auth/me", headers={"Authorization": "Bearer not.a.jwt"})
    assert bad_token.status_code == 401

    expired_token = create_access_token(
        user_id=user.id,
        username=user.username,
        role=user.role.value,
        expires_delta=timedelta(seconds=-5),
    )
    expired_res = client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert expired_res.status_code == 401


def test_authorization_helpers_admin_and_document_permissions(
    db_session: Session,
) -> None:
    """Admin checks and per-document read/process permissions behave accurately."""
    admin = create_initial_admin(
        db_session,
        username="admin",
        password="AdminStrongPassword1!",
    )
    user_a = create_user(
        db_session,
        username="user_a",
        password="UserAPassword1!",
        role=UserRole.USER,
    )
    user_b = create_user(
        db_session,
        username="user_b",
        password="UserBPassword1!",
        role=UserRole.USER,
    )

    # Admin role checks
    assert is_admin(admin) is True
    assert require_admin(admin) == admin
    assert is_admin(user_a) is False
    with pytest.raises(HTTPException) as exc_info:
        require_admin(user_a)
    assert exc_info.value.status_code == 403

    # Grant User A read permission on doc-1 only
    grant_document_permission(
        db_session,
        user_id=user_a.id,
        document_id="doc-1",
        permission=PermissionType.READ,
    )

    assert has_document_permission(db_session, user_a, "doc-1", PermissionType.READ) is True
    assert has_document_permission(db_session, user_a, "doc-1", PermissionType.PROCESS) is False
    assert has_document_permission(db_session, user_a, "doc-2", PermissionType.READ) is False
    assert has_document_permission(db_session, user_b, "doc-1", PermissionType.READ) is False

    # Admin can access documents by default
    assert has_document_permission(db_session, admin, "doc-1", PermissionType.PROCESS) is True

    # ensure_document_permission raises 403 when unauthorized
    with pytest.raises(HTTPException) as perm_exc:
        ensure_document_permission(db_session, user_b, "doc-1", PermissionType.READ)
    assert perm_exc.value.status_code == 403


def test_create_initial_admin_validation(db_session: Session) -> None:
    """Initial admin helper validates password length and prevents duplicate usernames."""
    with pytest.raises(ValueError):
        create_initial_admin(db_session, username="admin", password="short")

    admin = create_initial_admin(
        db_session,
        username="admin",
        password="ValidAdminPassword123!",
    )
    assert admin.role == UserRole.ADMIN

    with pytest.raises(UserAlreadyExistsError):
        create_initial_admin(
            db_session,
            username="admin",
            password="ValidAdminPassword123!",
        )
