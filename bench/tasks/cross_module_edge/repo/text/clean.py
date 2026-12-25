"""对外文本清洗接口。"""

from .normalize import collapse_ws


def clean(value):
    return collapse_ws(value).strip()
