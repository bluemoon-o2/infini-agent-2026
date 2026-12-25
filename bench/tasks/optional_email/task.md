# 任务：让 email 字段变为可选

`users.format_user(user)` 目前要求 user 字典同时包含 `name` 和 `email` 两个键，缺少 `email` 时会抛出 `KeyError`。

请修改实现，使 `email` 成为可选字段：

- 有 `email` 时仍返回 `"姓名 <邮箱>"`
- 没有 `email` 时只返回 `"姓名"`

保持 `from users import format_user` 的导出方式不变，不要用修改测试文件的方式解决。
