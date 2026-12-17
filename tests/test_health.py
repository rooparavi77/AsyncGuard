"""Tests for the TempAuth health-check and API documentation endpoints."""

from fastapi.testclient import TestClient

from app.main import app


def test_health_check() -> None:
    """GET /health returns expected healthy payload."""
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "project": "TempAuth",
    }


def test_swagger_docs_available() -> None:
    """GET /docs serves Swagger UI."""
    with TestClient(app) as client:
        response = client.get("/docs")

    assert response.status_code == 200
