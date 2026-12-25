from users import format_user


def test_with_email():
    assert format_user({"name": "Alice", "email": "a@example.com"}) == "Alice <a@example.com>"
