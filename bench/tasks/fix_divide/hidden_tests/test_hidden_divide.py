from calc.ops import divide


def test_divide_basic():
    assert divide(6, 2) == 3


def test_divide_float():
    assert divide(7, 2) == 3.5


def test_divide_more_cases():
    assert divide(-6, 2) == -3
    assert divide(0, 5) == 0
    assert divide(1, 4) == 0.25
