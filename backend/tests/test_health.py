from fastapi.testclient import TestClient
import pytest

from backend.db import engine
from backend.main import app


def test_public_origin_is_blocked_pending_data_rights(monkeypatch):
    monkeypatch.setenv("OPSPILOT_ORIGIN", "https://opspilot.example.com")
    with pytest.raises(ValueError, match="loopback origin"), TestClient(app):
        pass


def test_health_returns_ok() -> None:
    with TestClient(app) as client:
        response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_requires_database(monkeypatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    engine.cache_clear()

    with TestClient(app) as client:
        response = client.get("/api/v1/ready")

    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}
