from core import legacy_sum
from core.stats import sum_values


def test_new_name():
    assert sum_values([1, 2, 3, 4]) == 10


def test_old_name_still_works():
    assert legacy_sum([1, 2, 3]) == 6


def test_same_function():
    assert sum_values is legacy_sum


def test_legacy_import_from_module_and_empty():
    from core.stats import legacy_sum as legacy_from_module
    from core.stats import sum_values as new_from_module

    assert legacy_from_module([]) == 0
    assert new_from_module([2, 5]) == 7
    assert legacy_from_module is sum_values
