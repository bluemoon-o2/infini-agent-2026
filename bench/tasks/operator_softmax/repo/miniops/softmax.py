"""softmax 算子。"""

import math

from .shape import validate_nested


def softmax(values, axis=-1):
    dims = validate_nested(values)
    if len(dims) == 1:
        if axis not in (-1, 0):
            raise ValueError("axis out of range")
        exps = [math.exp(v) for v in values]
        total = sum(exps)
        return [e / total for e in exps]

    row = values[0]
    exps = [math.exp(v) for v in row]
    total = sum(exps)
    return [e / total for e in exps]
