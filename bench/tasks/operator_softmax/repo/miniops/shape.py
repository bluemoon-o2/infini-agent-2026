"""嵌套序列形状工具。"""


def validate_nested(values):
    """返回嵌套序列的形状；当前只做最基本的检查。"""
    if not isinstance(values, (list, tuple)) or len(values) == 0:
        raise ValueError("input must be a non-empty sequence")
    first = values[0]
    if isinstance(first, (list, tuple)):
        return (len(values), len(first))
    return (len(values),)
