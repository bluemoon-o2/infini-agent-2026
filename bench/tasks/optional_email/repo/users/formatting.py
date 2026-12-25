"""用户展示文本格式化。"""


def format_user(user):
    """返回 "姓名 <邮箱>" 形式的展示文本。"""
    return f"{user['name']} <{user['email']}>"
