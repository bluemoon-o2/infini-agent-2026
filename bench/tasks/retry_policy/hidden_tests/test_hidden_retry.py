import pytest

from netclient import Client, TransportError, delay_for


def test_retry_until_success_with_exponential_backoff():
    sleeps = []
    calls = {"n": 0}

    def transport(method, path, **kwargs):
        calls["n"] += 1
        if calls["n"] < 3:
            raise TransportError("busy", status=503)
        return "ok"

    client = Client(transport, max_attempts=3, base_delay=0.5, max_delay=8.0, sleep=sleeps.append)
    assert client.request("GET", "/x") == "ok"
    assert client.attempts == 3
    assert sleeps == [0.5, 1.0]


def test_max_attempts_exhausted():
    sleeps = []

    def transport(method, path, **kwargs):
        raise TransportError("down", status=503)

    client = Client(transport, max_attempts=4, base_delay=1.0, max_delay=2.5, sleep=sleeps.append)
    with pytest.raises(TransportError):
        client.request("PUT", "/item")
    assert client.attempts == 4
    assert sleeps == [1.0, 2.0, 2.5]


def test_retry_after_overrides_and_caps():
    sleeps = []

    def transport(method, path, **kwargs):
        raise TransportError("slow down", status=429, retry_after=1.5)

    client = Client(transport, max_attempts=2, base_delay=0.1, max_delay=5.0, sleep=sleeps.append)
    with pytest.raises(TransportError):
        client.request("HEAD", "/x")
    assert sleeps == [1.5]
    assert delay_for(1, base_delay=0.1, max_delay=1.0, retry_after=3) == 1.0


def test_post_and_patch_never_retried():
    for method in ("POST", "PATCH", "post"):
        def transport(m, p, **kwargs):
            raise TransportError("temporary", status=503, retryable=True)

        client = Client(transport, max_attempts=5, sleep=lambda s: None)
        with pytest.raises(TransportError):
            client.request(method, "/write")
        assert client.attempts == 1


def test_non_retryable_no_sleep():
    sleeps = []
    def transport(method, path, **kwargs):
        raise TransportError("bad request", status=400, retryable=False)
    client = Client(transport, max_attempts=3, sleep=sleeps.append)
    with pytest.raises(TransportError) as exc:
        client.request("GET", "/x")
    assert exc.value.status == 400
    assert sleeps == []
    assert client.attempts == 1


def test_validation():
    with pytest.raises(ValueError):
        delay_for(1, max_delay=0)
    with pytest.raises(ValueError):
        delay_for(1, base_delay=-1)
    with pytest.raises(ValueError):
        Client(lambda *a, **k: None, max_attempts=True)
