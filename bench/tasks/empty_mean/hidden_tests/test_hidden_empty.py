from stats import mean
from stats.mean import mean as mean_direct


def test_empty_returns_zero():
    assert mean([]) == 0


def test_empty_from_module():
    assert mean_direct([]) == 0


def test_normal_still_works():
    assert mean([2, 4, 6]) == 4.0


def test_mean_floats_and_single_value():
    from stats import mean

    assert mean([2.5]) == 2.5
    assert mean([-1.0, 1.0, 3.0]) == 1.0
    assert mean(()) == 0
