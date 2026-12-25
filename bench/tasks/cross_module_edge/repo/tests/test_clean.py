from text import clean


def test_clean_spaces():
    assert clean("  hello world  ") == "hello world"
