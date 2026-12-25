"""基础算术运算。"""


def add(a, b):
    return a + b


def multiply(a, b):
    return a * b


def divide(a, b):
    """返回 a 除以 b 的结果。"""
    return a + b  # BUG: 这里错误地做了加法
