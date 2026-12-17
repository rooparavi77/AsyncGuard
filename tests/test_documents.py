"""Tests for Stage 4 document management, access control, and admin permissions."""

from collections.abc import Generator
from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.database import Base, get_db
from app.main import create_app
from app.models.permission import DocumentPermission, PermissionType
from app.models.user import User, UserRole
from app.seed_dev import main as seed_dev_main, seed_development_data
from app.security.jwt import create_access_token
from app.services.auth_service import create_user


@pytest.fixture()
def db_session(tmp_path: Path) -> Generator[Session, None, None]:
    """Provide an isolated SQLite session per test."""
    db_file = tmp_path / "test_documents.db"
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


def _auth_header(user: User) -> dict[str, str]:
    """Build a Bearer authorization header for a given User."""
    token = create_access_token(
        user_id=user.id,
        username=user.username,
        role=user.role.value,
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def actors(db_session: Session) -> dict[str, User]:
    """Create Admin, User A, and User B for document tests."""
    admin = create_user(
        db_session,
        username="admin",
        password="AdminTestPassword1!",
        role=UserRole.ADMIN,
    )
    user_a = create_user(
        db_session,
        username="user_a",
        password="UserATestPassword1!",
        role=UserRole.USER,
    )
    user_b = create_user(
        db_session,
        username="user_b",
        password="UserBTestPassword1!",
        role=UserRole.USER,
    )
    return {"admin": admin, "user_a": user_a, "user_b": user_b}


def test_document_creation_and_owner_retrieval(
    client: TestClient,
    actors: dict[str, User],
) -> None:
    """Authenticated users can create synthetic documents and retrieve their own."""
    unauth = client.post(
        "/documents/",
        json={"title": "Unauth Doc", "content": "Synthetic content"},
    )
    assert unauth.status_code == 401

    res = client.post(
        "/documents/",
        headers=_auth_header(actors["user_a"]),
        json={
            "title": "Synthetic Research Memo",
            "content": "Synthetic content owned by User A.",
        },
    )
    assert res.status_code == 201
    created = res.json()
    assert created["title"] == "Synthetic Research Memo"
    assert created["owner_id"] == actors["user_a"].id

    # Owner can retrieve it
    get_owner = client.get(
        f"/documents/{created['id']}",
        headers=_auth_header(actors["user_a"]),
    )
    assert get_owner.status_code == 200
    assert get_owner.json()["content"] == "Synthetic content owned by User A."

    # Admin can retrieve it
    get_admin = client.get(
        f"/documents/{created['id']}",
        headers=_auth_header(actors["admin"]),
    )
    assert get_admin.status_code == 200

    # Unauthorized User B is rejected
    get_b = client.get(
        f"/documents/{created['id']}",
        headers=_auth_header(actors["user_b"]),
    )
    assert get_b.status_code == 403


def test_permission_grant_view_revoke_and_duplicate_prevention(
    client: TestClient,
    actors: dict[str, User],
) -> None:
    """Admin can grant, inspect, and revoke permissions; unauthorized access is blocked."""
    doc_res = client.post(
        "/documents/",
        headers=_auth_header(actors["admin"]),
        json={
            "title": "Synthetic Policy Doc",
            "content": "Synthetic restricted content.",
        },
    )
    assert doc_res.status_code == 201
    doc_id = doc_res.json()["id"]

    # Initially User A and User B cannot access
    assert (
        client.get(
            f"/documents/{doc_id}",
            headers=_auth_header(actors["user_a"]),
        ).status_code
        == 403
    )

    # Grant READ permission to User A
    grant_res = client.post(
        f"/admin/documents/{doc_id}/permissions",
        headers=_auth_header(actors["admin"]),
        json={"user_id": actors["user_a"].id, "permission": "read"},
    )
    assert grant_res.status_code == 201
    grant_data = grant_res.json()
    assert grant_data["user_id"] == actors["user_a"].id
    assert grant_data["document_id"] == str(doc_id)
    assert grant_data["permission"] == "read"
    assert grant_data["created_at"] is not None
    assert grant_data["revoked_at"] is None

    # Duplicate active permission is rejected
    dup_res = client.post(
        f"/admin/documents/{doc_id}/permissions",
        headers=_auth_header(actors["admin"]),
        json={"user_id": actors["user_a"].id, "permission": "read"},
    )
    assert dup_res.status_code == 409

    # Non-existent document or user returns 404
    assert (
        client.post(
            "/admin/documents/99999/permissions",
            headers=_auth_header(actors["admin"]),
            json={"user_id": actors["user_a"].id, "permission": "read"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/admin/documents/{doc_id}/permissions",
            headers=_auth_header(actors["admin"]),
            json={"user_id": 99999, "permission": "read"},
        ).status_code
        == 404
    )

    # User A can now read the document
    assert (
        client.get(
            f"/documents/{doc_id}",
            headers=_auth_header(actors["user_a"]),
        ).status_code
        == 200
    )

    # Granting only PROCESS permission to User B does NOT grant READ access
    grant_proc = client.post(
        f"/admin/documents/{doc_id}/permissions",
        headers=_auth_header(actors["admin"]),
        json={"user_id": actors["user_b"].id, "permission": "process"},
    )
    assert grant_proc.status_code == 201
    assert (
        client.get(
            f"/documents/{doc_id}",
            headers=_auth_header(actors["user_b"]),
        ).status_code
        == 403
    )

    # Revoke User A's permission and verify timestamp & immediate access denial
    revoke_res = client.delete(
        f"/admin/documents/{doc_id}/permissions/{actors['user_a'].id}",
        headers=_auth_header(actors["admin"]),
    )
    assert revoke_res.status_code == 200
    revoked_list = revoke_res.json()["revoked_permissions"]
    assert len(revoked_list) == 1
    assert revoked_list[0]["revoked_at"] is not None

    assert (
        client.get(
            f"/documents/{doc_id}",
            headers=_auth_header(actors["user_a"]),
        ).status_code
        == 403
    )

    # Admin can view full permission history (created_at & revoked_at)
    list_perms = client.get(
        f"/admin/documents/{doc_id}/permissions",
        headers=_auth_header(actors["admin"]),
    )
    assert list_perms.status_code == 200
    assert len(list_perms.json()) == 2


def test_admin_only_permission_management_enforced(
    client: TestClient,
    actors: dict[str, User],
) -> None:
    """Non-admin users receive 403 on all /admin/documents permission endpoints."""
    doc_res = client.post(
        "/documents/",
        headers=_auth_header(actors["user_a"]),
        json={"title": "User A Owned Doc", "content": "Synthetic owner content."},
    )
    doc_id = doc_res.json()["id"]

    # Even the document owner (non-admin) cannot use /admin endpoints
    assert (
        client.post(
            f"/admin/documents/{doc_id}/permissions",
            headers=_auth_header(actors["user_a"]),
            json={"user_id": actors["user_b"].id, "permission": "read"},
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/admin/documents/{doc_id}/permissions",
            headers=_auth_header(actors["user_a"]),
        ).status_code
        == 403
    )
    assert (
        client.delete(
            f"/admin/documents/{doc_id}/permissions/{actors['user_b'].id}",
            headers=_auth_header(actors["user_b"]),
        ).status_code
        == 403
    )


def test_list_accessible_documents_filtered_by_user(
    client: TestClient,
    actors: dict[str, User],
) -> None:
    """GET /documents/ lists only owned or readable documents for non-admins."""
    doc_admin = client.post(
        "/documents/",
        headers=_auth_header(actors["admin"]),
        json={"title": "Admin Synthetic Doc", "content": "Synthetic 1"},
    ).json()
    doc_a = client.post(
        "/documents/",
        headers=_auth_header(actors["user_a"]),
        json={"title": "User A Synthetic Doc", "content": "Synthetic 2"},
    ).json()
    doc_b = client.post(
        "/documents/",
        headers=_auth_header(actors["user_b"]),
        json={"title": "User B Synthetic Doc", "content": "Synthetic 3"},
    ).json()

    # Grant User A read access to Admin's doc
    client.post(
        f"/admin/documents/{doc_admin['id']}/permissions",
        headers=_auth_header(actors["admin"]),
        json={"user_id": actors["user_a"].id, "permission": "read"},
    )

    list_a = client.get("/documents/", headers=_auth_header(actors["user_a"])).json()
    assert {item["id"] for item in list_a} == {doc_admin["id"], doc_a["id"]}

    list_b = client.get("/documents/", headers=_auth_header(actors["user_b"])).json()
    assert {item["id"] for item in list_b} == {doc_b["id"]}

    list_admin = client.get("/documents/", headers=_auth_header(actors["admin"])).json()
    assert {item["id"] for item in list_admin} == {
        doc_admin["id"],
        doc_a["id"],
        doc_b["id"],
    }


def test_delete_document_owner_or_admin_only(
    client: TestClient,
    actors: dict[str, User],
    db_session: Session,
) -> None:
    """Only document owner or admin can delete a document, cleaning up permissions."""
    doc_a = client.post(
        "/documents/",
        headers=_auth_header(actors["user_a"]),
        json={"title": "Deletable Synthetic Doc", "content": "Synthetic delete test."},
    ).json()
    doc_id = doc_a["id"]

    # Grant User B read permission; User B still must NOT be able to delete
    client.post(
        f"/admin/documents/{doc_id}/permissions",
        headers=_auth_header(actors["admin"]),
        json={"user_id": actors["user_b"].id, "permission": "read"},
    )
    del_b = client.delete(
        f"/documents/{doc_id}",
        headers=_auth_header(actors["user_b"]),
    )
    assert del_b.status_code == 403

    # Owner can delete
    del_a = client.delete(
        f"/documents/{doc_id}",
        headers=_auth_header(actors["user_a"]),
    )
    assert del_a.status_code == 200
    assert del_a.json()["document_id"] == doc_id

    # Associated permissions were cleaned up
    remaining_perms = db_session.execute(
        select(DocumentPermission).where(DocumentPermission.document_id == str(doc_id))
    ).scalars().all()
    assert remaining_perms == []

    # Admin can delete another user's document
    doc_b = client.post(
        "/documents/",
        headers=_auth_header(actors["user_b"]),
        json={"title": "Admin Deleted Doc", "content": "Synthetic admin delete test."},
    ).json()
    del_admin = client.delete(
        f"/documents/{doc_b['id']}",
        headers=_auth_header(actors["admin"]),
    )
    assert del_admin.status_code == 200
    assert (
        client.get(
            f"/documents/{doc_b['id']}",
            headers=_auth_header(actors["admin"]),
        ).status_code
        == 404
    )


def test_seed_development_data_idempotent(db_session: Session) -> None:
    """Development seed creates admin, user_a, user_b, and two synthetic documents."""
    first = seed_development_data(
        db_session,
        admin_password="DevAdminPass123!",
        user_a_password="DevUserAPass123!",
        user_b_password="DevUserBPass123!",
    )
    assert first["admin"].role == UserRole.ADMIN  # type: ignore[union-attr]
    assert first["user_a"].role == UserRole.USER  # type: ignore[union-attr]
    assert first["user_b"].role == UserRole.USER  # type: ignore[union-attr]
    assert len(first["documents"]) == 2  # type: ignore[arg-type]

    # Running a second time reuses records without duplicating
    second = seed_development_data(
        db_session,
        admin_password="DevAdminPass123!",
        user_a_password="DevUserAPass123!",
        user_b_password="DevUserBPass123!",
    )
    assert [d.id for d in first["documents"]] == [d.id for d in second["documents"]]  # type: ignore[union-attr]


def test_seed_dev_cli_main_captures_ids_without_detached_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """seed_dev.main() completes without DetachedInstanceError after session closes."""
    db_file = tmp_path / "test_seed_cli.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
    )
    testing_session_local = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    try:
        monkeypatch.setattr("app.seed_dev.init_db", lambda: None)
        monkeypatch.setattr("app.seed_dev.SessionLocal", testing_session_local)
        monkeypatch.setenv("TEMPAUTH_ADMIN_PASSWORD", "DevAdminPass123!")
        monkeypatch.setenv("TEMPAUTH_USER_A_PASSWORD", "DevUserAPass123!")
        monkeypatch.setenv("TEMPAUTH_USER_B_PASSWORD", "DevUserBPass123!")

        exit_code = seed_dev_main()
        captured = capsys.readouterr()

        assert exit_code == 0
        assert "ids: [1, 2]" in captured.out
    finally:
        engine.dispose()
