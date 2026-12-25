from app import get_timeout, request


def test_get_timeout_returns_int():
    assert isinstance(get_timeout(), int)


def test_request_format():
    assert request("https://example.com").startswith("request https://example.com timeout=")
