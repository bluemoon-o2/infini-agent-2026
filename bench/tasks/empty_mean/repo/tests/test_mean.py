from stats import mean


def test_mean_normal():
    assert mean([1, 2, 3]) == 2.0
