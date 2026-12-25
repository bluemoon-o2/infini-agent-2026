import pytest

from netclient import Client, TransportError


def test_success_first_attempt():
    calls = []

    def transport(method, path, **kwargs):
        calls.append((method, path, kwargs))
        return {"ok": True}

    client = Client(transport)
    assert client.request("GET", "/health") == {"ok": True}
    assert client.attempts == 1
    assert calls == [("GET", "/health", {})]


def test_non_retryable_error_raises():
    def transport(method, path, **kwargs):
        raise TransportError("not found", status=404, retryable=False)

    client = Client(transport)
    with pytest.raises(TransportError):
        client.request("GET", "/missing")
    assert client.attempts == 1


def test_post_not_retried_baseline():
    def transport(method, path, **kwargs):
        raise TransportError("temporary", status=503, retryable=True)

    client = Client(transport)
    with pytest.raises(TransportError):
        client.request("POST", "/submit")
    assert client.attempts == 1


def test_invalid_max_attempts():
    with pytest.raises(ValueError):
        Client(lambda *a, **k: None, max_attempts=0)
