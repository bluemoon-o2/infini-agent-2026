from svc import list_page, paginate


def test_paginate_single_page():
    items = [{"id": 1}, {"id": 2}]
    result = paginate(items, limit=10)
    assert result["items"] == items
    assert result["next_cursor"] is None


def test_legacy_list_page_still_works():
    items = list(range(5))
    assert list_page(items, 1, 2) == [0, 1]
    assert list_page(items, 3, 2) == [4]


def test_legacy_validation():
    import pytest

    with pytest.raises(ValueError):
        list_page([], 0, 2)
    with pytest.raises(ValueError):
        list_page([], 1, 0)
