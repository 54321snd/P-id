import pytest

from backend.app.config import Settings


def test_development_defaults(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    s = Settings(_env_file=None)
    assert s.debug is True
    assert s.database_url.startswith("sqlite:///")


def test_testing_uses_in_memory_db(monkeypatch):
    monkeypatch.setenv("APP_ENV", "testing")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert Settings(_env_file=None).database_url == "sqlite:///:memory:"


def test_production_requires_database_url(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ValueError, match="DATABASE_URL"):
        Settings(_env_file=None)


def test_env_var_overrides_profile(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DATABASE_URL", "mssql+pyodbc://example")
    monkeypatch.setenv("LOG_LEVEL", "ERROR")
    s = Settings(_env_file=None)
    assert s.database_url == "mssql+pyodbc://example"
    assert s.log_level == "ERROR"
