def paginate(items, cursor=None, limit=10):
    items = list(items)
    return {"items": items[:limit], "next_cursor": None}
