"""内部文本归一化工具。"""


def collapse_ws(value):
    """把空白折叠成单个空格。"""
    return " ".join(value.split(" "))
