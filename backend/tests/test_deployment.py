import pytest

from backend.deployment import require_demo_location
from backend.security import trusted_origin


def test_only_explicitly_enabled_synthetic_demo_can_use_public_https(monkeypatch):
    monkeypatch.setenv("OPSPILOT_ORIGIN", "https://demo.example.invalid")
    monkeypatch.setenv("OPSPILOT_MODE", "private")
    monkeypatch.setenv("OPSPILOT_ALLOW_PUBLIC_DEMO", "1")
    with pytest.raises(ValueError, match="requires"):
        trusted_origin()
    monkeypatch.setenv("OPSPILOT_MODE", "synthetic-demo")
    monkeypatch.delenv("OPSPILOT_ALLOW_PUBLIC_DEMO")
    with pytest.raises(ValueError, match="requires"):
        trusted_origin()
    monkeypatch.setenv("OPSPILOT_ALLOW_PUBLIC_DEMO", "1")
    assert trusted_origin() == "https://demo.example.invalid"
    monkeypatch.setenv("OPSPILOT_ORIGIN", "http://demo.example.invalid")
    with pytest.raises(ValueError, match="requires"):
        trusted_origin()


def test_synthetic_profile_rejects_private_database_and_mount(monkeypatch, tmp_path):
    monkeypatch.setenv("OPSPILOT_DATA_DIR", str(tmp_path / "synthetic-demo"))
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://localhost/opspilot")
    with pytest.raises(ValueError, match="isolated"):
        require_demo_location()
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://localhost/opspilot_demo")
    monkeypatch.setenv("OPSPILOT_DATA_DIR", str(tmp_path / "data"))
    with pytest.raises(ValueError, match="isolated"):
        require_demo_location()
    monkeypatch.setenv("OPSPILOT_DATA_DIR", str(tmp_path / "synthetic-demo"))
    require_demo_location()
