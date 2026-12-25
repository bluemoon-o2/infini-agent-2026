from users import format_user
from users.formatting import format_user as direct


def test_email_present():
    assert format_user({"name": "Alice", "email": "a@example.com"}) == "Alice <a@example.com>"


def test_email_missing():
    assert format_user({"name": "Alice"}) == "Alice"


def test_direct_import():
    assert direct({"name": "Bob"}) == "Bob"


def test_format_user_more_cases():
    from users import format_user

    assert format_user({"name": "A", "email": "a@x"}) == "A <a@x>"
    assert format_user({"name": "B"}) == "B"
    assert format_user({"name": "C", "email": "c@x", "extra": 1}) == "C <c@x>"
