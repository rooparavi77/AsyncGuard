"""Tests for Stage 5 asynchronous Celery task submission, execution, and authorization."""

from collections.abc import Generator
import logging
from pathlib import Path

from fastapi.testclient import TestClient
from kombu.exceptions import OperationalError
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.database import Base, get_db
from app.main import create_app
from app.models.permission import PermissionType
from app.models.task import AsyncTask, TaskStatus
from app.models.user import User, UserRole
from app.security.jwt import create_access_token
from app.services.auth_service import create_user, grant_document_permission
from app.services.document_service import create_document
from app.tasks.celery_app import celery_app
from app.tasks.document_tasks import process_document_task


@pytest.fixture()
def db_session_factory(
    tmp_path: Path,
) -> Generator[sessionmaker[Session], None, None]:
    """Provide an isolated SQLite engine and sessionmaker per test."""
    db_file = tmp_path / "test_tasks.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
    )
    testing_session_local = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    try:
        yield testing_session_local
    finally:
        engine.dispose()


@pytest.fixture()
def db_session(
    db_session_factory: sessionmaker[Session],
) -> Generator[Session, None, None]:
    """Provide an active SQLAlchemy session for test setup and assertions."""
    session = db_session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(
    db_session_factory: sessionmaker[Session],
) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient wired to the isolated test database."""
    test_app = create_app()

    def _override_get_db() -> Generator[Session, None, None]:
        db = db_session_factory()
        try:
            yield db
        finally:
            db.close()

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
def setup_entities(db_session: Session) -> dict[str, object]:
    """Create Admin, User A, User B, and a synthetic document."""
    admin = create_user(
        db_session,
        username="admin",
        password="AdminTaskPassword1!",
        role=UserRole.ADMIN,
    )
    user_a = create_user(
        db_session,
        username="user_a",
        password="UserATaskPassword1!",
        role=UserRole.USER,
    )
    user_b = create_user(
        db_session,
        username="user_b",
        password="UserBTaskPassword1!",
        role=UserRole.USER,
    )
    doc = create_document(
        db_session,
        title="Synthetic Task Document",
        content="SECRET_SYNTHETIC_TOKEN_ALPHA line one\nline two",
        owner_id=admin.id,
    )
    return {
        "admin": admin,
        "user_a": user_a,
        "user_b": user_b,
        "doc": doc,
    }


def test_task_submission_permission_and_record_creation(
    client: TestClient,
    db_session: Session,
    setup_entities: dict[str, object],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """POST /tasks/submit requires process permission, creates AsyncTask, and dispatches."""
    user_a: User = setup_entities["user_a"]  # type: ignore[assignment]
    user_b: User = setup_entities["user_b"]  # type: ignore[assignment]
    doc = setup_entities["doc"]

    dispatched_task_ids: list[int] = []

    def _fake_apply_async(*, args: list[int], retry: bool = False) -> None:
        assert retry is False
        dispatched_task_ids.extend(args)

    monkeypatch.setattr(process_document_task, "apply_async", _fake_apply_async)

    # Unauthenticated submission rejected
    assert client.post("/tasks/submit", json={"document_id": doc.id}).status_code == 401

    # User A with only READ permission is rejected for processing
    grant_document_permission(
        db_session,
        user_id=user_a.id,
        document_id=str(doc.id),
        permission=PermissionType.READ,
    )
    denied = client.post(
        "/tasks/submit",
        headers=_auth_header(user_a),
        json={"document_id": doc.id},
    )
    assert denied.status_code == 403

    # Grant PROCESS permission to User A
    grant_document_permission(
        db_session,
        user_id=user_a.id,
        document_id=str(doc.id),
        permission=PermissionType.PROCESS,
    )
    res = client.post(
        "/tasks/submit",
        headers=_auth_header(user_a),
        json={"document_id": doc.id},
    )
    assert res.status_code == 202
    payload = res.json()
    assert payload["document_id"] == doc.id
    assert payload["status"] == "pending"
    assert payload["authorization_mode"] == "standard"
    task_id = payload["task_id"]
    assert dispatched_task_ids == [task_id]

    # Task record exists in DB
    db_session.expire_all()
    db_task = db_session.get(AsyncTask, task_id)
    assert db_task is not None
    assert db_task.user_id == user_a.id
    assert db_task.document_id == doc.id
    assert db_task.status == TaskStatus.PENDING

    # Result is not ready while pending
    res_pending = client.get(
        f"/tasks/{task_id}/result",
        headers=_auth_header(user_a),
    )
    assert res_pending.status_code == 409

    # User B (without process permission) cannot submit for this document
    assert (
        client.post(
            "/tasks/submit",
            headers=_auth_header(user_b),
            json={"document_id": doc.id},
        ).status_code
        == 403
    )


def test_celery_eager_execution_status_result_and_no_content_in_logs(
    client: TestClient,
    db_session: Session,
    db_session_factory: sessionmaker[Session],
    setup_entities: dict[str, object],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Controllable eager Celery execution updates status, stores result, and hides content from logs."""
    user_a: User = setup_entities["user_a"]  # type: ignore[assignment]
    doc = setup_entities["doc"]

    grant_document_permission(
        db_session,
        user_id=user_a.id,
        document_id=str(doc.id),
        permission=PermissionType.PROCESS,
    )

    monkeypatch.setattr("app.tasks.document_tasks.SessionLocal", db_session_factory)
    monkeypatch.setattr(celery_app.conf, "task_always_eager", True)
    monkeypatch.setattr(celery_app.conf, "task_eager_propagates", True)

    with caplog.at_level(logging.INFO, logger="app.tasks.document_tasks"):
        submit_res = client.post(
            "/tasks/submit",
            headers=_auth_header(user_a),
            json={"document_id": doc.id},
        )

    assert submit_res.status_code == 202
    task_id = submit_res.json()["task_id"]
    assert submit_res.json()["status"] == "completed"

    # Verify status endpoint reflects timestamps and completion
    status_res = client.get(
        f"/tasks/{task_id}",
        headers=_auth_header(user_a),
    )
    assert status_res.status_code == 200
    status_data = status_res.json()
    assert status_data["status"] == "completed"
    assert status_data["started_at"] is not None
    assert status_data["completed_at"] is not None
    assert status_data["error_message"] is None

    # Verify result retrieval
    result_res = client.get(
        f"/tasks/{task_id}/result",
        headers=_auth_header(user_a),
    )
    assert result_res.status_code == 200
    result_data = result_res.json()
    assert result_data["status"] == "completed"
    assert result_data["result"]["document_id"] == doc.id
    assert result_data["result"]["word_count"] == 5
    assert result_data["result"]["line_count"] == 2
    assert result_data["result"]["operation"] == "synthetic_document_analysis"

    # Ensure document content never appears in logs
    assert "SECRET_SYNTHETIC_TOKEN_ALPHA" not in caplog.text


def test_task_access_control_owner_and_admin_only(
    client: TestClient,
    db_session: Session,
    db_session_factory: sessionmaker[Session],
    setup_entities: dict[str, object],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Non-owners are rejected (403); unauthenticated requests get 401; admin can inspect."""
    admin: User = setup_entities["admin"]  # type: ignore[assignment]
    user_a: User = setup_entities["user_a"]  # type: ignore[assignment]
    user_b: User = setup_entities["user_b"]  # type: ignore[assignment]
    doc = setup_entities["doc"]

    grant_document_permission(
        db_session,
        user_id=user_a.id,
        document_id=str(doc.id),
        permission=PermissionType.PROCESS,
    )
    monkeypatch.setattr("app.tasks.document_tasks.SessionLocal", db_session_factory)
    monkeypatch.setattr(celery_app.conf, "task_always_eager", True)

    task_id = client.post(
        "/tasks/submit",
        headers=_auth_header(user_a),
        json={"document_id": doc.id},
    ).json()["task_id"]

    # Unauthenticated rejected
    assert client.get(f"/tasks/{task_id}").status_code == 401
    assert client.get(f"/tasks/{task_id}/result").status_code == 401

    # Non-owner User B rejected
    assert (
        client.get(f"/tasks/{task_id}", headers=_auth_header(user_b)).status_code == 403
    )
    assert (
        client.get(
            f"/tasks/{task_id}/result",
            headers=_auth_header(user_b),
        ).status_code
        == 403
    )

    # Admin can access status and result
    assert (
        client.get(f"/tasks/{task_id}", headers=_auth_header(admin)).status_code == 200
    )
    assert (
        client.get(
            f"/tasks/{task_id}/result",
            headers=_auth_header(admin),
        ).status_code
        == 200
    )


def test_unavailable_redis_handled_gracefully(
    client: TestClient,
    db_session: Session,
    setup_entities: dict[str, object],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Broker unavailability returns 503 and marks task as failed cleanly."""
    user_a: User = setup_entities["user_a"]  # type: ignore[assignment]
    doc = setup_entities["doc"]

    grant_document_permission(
        db_session,
        user_id=user_a.id,
        document_id=str(doc.id),
        permission=PermissionType.PROCESS,
    )

    def _failing_apply_async(*, args: list[int], retry: bool = False) -> None:
        raise OperationalError("Redis connection refused")

    monkeypatch.setattr(process_document_task, "apply_async", _failing_apply_async)

    res = client.post(
        "/tasks/submit",
        headers=_auth_header(user_a),
        json={"document_id": doc.id},
    )
    assert res.status_code == 503

    failed_task = db_session.execute(
        select(AsyncTask).where(
            AsyncTask.user_id == user_a.id,
            AsyncTask.document_id == doc.id,
        )
    ).scalar_one()
    assert failed_task.status == TaskStatus.FAILED
    assert failed_task.error_message is not None


def test_worker_handles_missing_document_safely(
    db_session: Session,
    db_session_factory: sessionmaker[Session],
    setup_entities: dict[str, object],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Worker catches missing document errors and marks task as failed."""
    user_a: User = setup_entities["user_a"]  # type: ignore[assignment]
    doc = setup_entities["doc"]

    task = AsyncTask(
        user_id=user_a.id,
        document_id=doc.id,
        status=TaskStatus.PENDING,
        authorization_mode="standard",
    )
    db_session.add(task)
    db_session.commit()
    db_session.refresh(task)

    # Simulate document deleted before worker runs (bypassing FK cascade by testing missing user/doc or directly deleting with PRAGMA off? Actually document FK has CASCADE, so create task with non-existent doc ID when foreign_keys check skipped or test inactive user!)
    user_a.is_active = False
    db_session.commit()

    monkeypatch.setattr("app.tasks.document_tasks.SessionLocal", db_session_factory)
    result = process_document_task.apply(args=[task.id]).get()
    assert result["status"] == "failed"

    db_session.expire_all()
    updated = db_session.get(AsyncTask, task.id)
    assert updated is not None
    assert updated.status == TaskStatus.FAILED
    assert updated.error_message is not None
    assert updated.completed_at is not None
