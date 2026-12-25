import copy
import math

import pytest

from miniops import softmax


def test_large_values_no_overflow():
    out = softmax([1000.0, 1001.0, 1002.0])
    assert math.isclose(sum(out), 1.0, rel_tol=1e-9)
    assert out[2] > out[1] > out[0]


def test_2d_rows_axis_default_and_one():
    data = [[1.0, 2.0], [3.0, 3.0]]
    out = softmax(data)
    assert len(out) == 2 and all(len(row) == 2 for row in out)
    assert math.isclose(sum(out[0]), 1.0, rel_tol=1e-9)
    assert math.isclose(sum(out[1]), 1.0, rel_tol=1e-9)
    assert math.isclose(out[1][0], 0.5) and math.isclose(out[1][1], 0.5)
    assert softmax(data, axis=1) == out


def test_2d_columns_axis_zero():
    data = [[1.0, 10.0], [2.0, 10.0]]
    out = softmax(data, axis=0)
    assert len(out) == 2
    assert math.isclose(out[0][0] + out[1][0], 1.0, rel_tol=1e-9)
    assert math.isclose(out[0][1], 0.5) and math.isclose(out[1][1], 0.5)
    assert out[1][0] > out[0][0]


def test_tuple_input_and_no_mutation():
    data = ((1.0, 2.0), (3.0, 4.0))
    snapshot = copy.deepcopy(data)
    out = softmax(data)
    assert isinstance(out, list) and isinstance(out[0], list)
    assert data == snapshot


def test_empty_and_ragged_rejected():
    with pytest.raises(ValueError):
        softmax([])
    with pytest.raises(ValueError):
        softmax([[]])
    with pytest.raises(ValueError):
        softmax([[1.0, 2.0], [3.0]])
    with pytest.raises(ValueError):
        softmax([1.0, [2.0]])


def test_invalid_axis_rejected():
    with pytest.raises(ValueError):
        softmax([1.0, 2.0], axis=2)
    with pytest.raises(ValueError):
        softmax([[1.0, 2.0]], axis=3)
