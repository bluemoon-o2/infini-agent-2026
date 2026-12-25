import copy

import pytest

from svc import list_page, paginate


def test_walk_all_pages():
    items = [{"id": i, "name": f"n{i}"} for i in range(7)]
    seen = []
    cursor = None
    pages = 0
    while True:
        result = paginate(items, cursor=cursor, limit=3)
        assert len(result["items"]) <= 3
        seen.extend(result["items"])
        pages += 1
        cursor = result["next_cursor"]
        if cursor is None:
            break
    assert pages == 3
    assert seen == items


def test_last_page_cursor_none_and_empty():
    items = [{"id": 1}, {"id": 2}, {"id": 3}]
    first = paginate(items, limit=2)
    assert first["next_cursor"] is not None
    second = paginate(items, cursor=first["next_cursor"], limit=2)
    assert second["items"] == [{"id": 3}]
    assert second["next_cursor"] is None
    assert paginate([], limit=5) == {"items": [], "next_cursor": None}


def test_invalid_cursor_rejected():
    items = [{"id": 1}, {"id": 2}]
    for bad in ["garbage", base64ish := "eyJ2IjoxfQ", "", "0"]:
        with pytest.raises(ValueError):
            paginate(items, cursor=bad, limit=1)


def test_limit_validation():
    items = [{"id": 1}]
    for bad in [0, 101, -1, True, "5", 1.5]:
        with pytest.raises(ValueError):
            paginate(items, limit=bad)


def test_input_not_mutated():
    items = [{"id": 1, "tags": ["a"]}, {"id": 2, "tags": ["b"]}]
    snapshot = copy.deepcopy(items)
    result = paginate(items, limit=1)
    result["items"][0]["tags"].append("x")
    assert items == snapshot


def test_legacy_unaffected():
    assert list_page(list(range(6)), 2, 2) == [2, 3]
    with pytest.raises(ValueError):
        list_page([1, 2], 1, 0)
