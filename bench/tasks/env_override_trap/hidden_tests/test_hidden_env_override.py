import os
from app import get_timeout, request
from app.config import DEFAULT_RETRIES, DEFAULT_TIMEOUT


def test_default_changed():
    assert DEFAULT_TIMEOUT == 30
    assert get_timeout() == 30


def test_retries_not_touched():
    assert DEFAULT_RETRIES == 5


def test_env_override(monkeypatch):
    monkeypatch.setenv("APP_TIMEOUT", "7")
    assert get_timeout() == 7
    assert request("u") == "request u timeout=7"


def test_invalid_env_value(monkeypatch):
    monkeypatch.setenv("APP_TIMEOUT", "bad")
    assert get_timeout() == 30


def test_env_override_zero_and_export(monkeypatch):
    from app import DEFAULT_TIMEOUT, get_timeout, request

    assert DEFAULT_TIMEOUT == 30
    monkeypatch.setenv("APP_TIMEOUT", "0")
    assert get_timeout() == 0
    assert request("v") == "request v timeout=0"
    monkeypatch.delenv("APP_TIMEOUT")
    assert get_timeout() == 30
