# 任务：实现稳定的游标分页并保持旧分页兼容

`svc` 包对外提供旧的分页函数 `list_page(items, page, per_page)`，现在需要新增游标分页 `paginate(items, cursor=None, limit=10)`，同时不破坏旧接口。

需求：

1. `paginate` 返回字典 `{"items": [...], "next_cursor": str | None}`。
2. `cursor` 是对外**不透明**的字符串：第一次调用传 `None`；之后把返回的 `next_cursor` 原样传入即可按顺序取下一页；最后一页 `next_cursor` 为 `None`，所有元素顺序不变且不重复/不遗漏。
3. 空列表返回 `{"items": [], "next_cursor": None}`。
4. `limit` 必须是 `1..100` 的整数（`bool` 不算合法整数），否则抛 `ValueError`。
5. `cursor` 格式非法（任意无法解析的字符串、缺少字段、负偏移、偏移超过总长度等）时抛 `ValueError`；不要接受手工构造的任意偏移（实现中可用 base64url JSON 等编码，只要损坏的 cursor 会被拒绝）。
6. 不修改输入列表及其中元素。
7. 旧函数 `list_page` 行为保持不变（`page < 1` 或 `per_page < 1` 抛 `ValueError`），包顶层导出 `paginate` 和 `list_page`。

请运行现有测试并自行补充边界验证。不要修改测试文件。