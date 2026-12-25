# 任务：为 HTTP 客户端实现重试策略

`netclient` 提供一个可注入 transport 与 sleep 的轻量客户端。当前 `Client.request` 只尝试一次，`delay_for` 也不正确。

请实现以下行为，保持公开 API 与现有测试兼容：

1. `Client(transport, max_attempts=3, base_delay=0.5, max_delay=8.0, sleep=None)`：
   - `max_attempts` 必须为 >= 1 的整数，否则构造时抛 `ValueError`。
   - `sleep` 默认是一个什么也不做的函数（便于测试）；每次真正重试前调用一次 `sleep(delay)`。
   - `attempts` 统计累计实际调用 transport 的次数。
2. `Client.request(method, path, **kwargs)` 调用 `self.transport(method, path, **kwargs)`：
   - 仅对幂等方法 `GET`、`HEAD`、`PUT`、`DELETE`、`OPTIONS` 重试；`POST`、`PATCH` 以及未知方法即使失败也不重试。
   - 只在 transport 抛出 `TransportError` 且 `error.retryable` 为真时重试；`retryable=False` 的错误立即抛出。
   - 最多总共尝试 `max_attempts` 次；仍失败时抛出最后一次异常；成功时立即返回结果。
3. 退避策略 `delay_for(attempt, base_delay=0.5, max_delay=8.0, retry_after=None)`：
   - `attempt` 从 1 开始；无 `retry_after` 时等待 `min(max_delay, base_delay * 2 ** (attempt - 1))`。
   - 如果 `error.retry_after` 不为 `None`，优先使用 `min(max_delay, retry_after)`。
   - 所有等待时间不得为负；`max_delay <= 0` 或 `base_delay < 0` 抛 `ValueError`。
4. `TransportError(message, status=None, retryable=True, retry_after=None)` 保留现有属性与 `str` 行为。

请运行现有测试并自行验证。不要修改测试文件。