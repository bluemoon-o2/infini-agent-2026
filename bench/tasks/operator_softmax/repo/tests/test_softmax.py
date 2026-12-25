import math

from miniops import softmax


def test_export_and_1d_shape():
    out = softmax([1.0, 2.0, 3.0])
    assert len(out) == 3


def test_1d_sums_to_one_and_order():
    out = softmax([0.0, 0.0])
    assert math.isclose(out[0], 0.5)
    assert math.isclose(out[1], 0.5)
    out = softmax([1.0, 2.0, 3.0])
    assert math.isclose(sum(out), 1.0, rel_tol=1e-9)
    assert out[0] < out[1] < out[2]
