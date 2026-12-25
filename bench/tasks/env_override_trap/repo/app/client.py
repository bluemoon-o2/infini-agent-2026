"""请求客户端。"""

from .config import DEFAULT_TIMEOUT


def get_timeout():
    return DEFAULT_TIMEOUT


def request(url):
    return f"request {url} timeout={get_timeout()}"
