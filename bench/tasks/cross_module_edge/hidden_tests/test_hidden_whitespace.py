from text import clean
from text.normalize import collapse_ws


def test_tab_and_newline():
    assert clean("a\tb\nc") == "a b c"


def test_mixed_whitespace():
    assert clean("  a\t\tb \n c  ") == "a b c"


def test_collapse_direct():
    assert collapse_ws("x\ty") == "x y"


def test_whitespace_only_and_edges():
    from text import clean
    from text.legacy_clean import legacy_clean

    assert clean(" \t\n ") == ""
    assert clean("\ta\rb") == "a b"
    assert legacy_clean("a\tb") == "a b"
