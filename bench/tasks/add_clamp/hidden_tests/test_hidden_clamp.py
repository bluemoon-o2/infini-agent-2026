from utils import clamp
from utils.math import clamp as clamp_from_module


def test_clamp_below():
    assert clamp(-1, 0, 10) == 0


def test_clamp_above():
    assert clamp(11, 0, 10) == 10


def test_clamp_inside():
    assert clamp(5, 0, 10) == 5


def test_export_from_module():
    assert clamp_from_module(7, 0, 10) == 7


def test_clamp_boundaries_and_floats():
    from utils import clamp

    assert clamp(5, 5, 10) == 5
    assert clamp(10, 0, 10) == 10
    assert clamp(-1.5, -1.0, 2.0) == -1.0
    assert clamp(0.25, -1.0, 2.0) == 0.25
