# 任务：完善推理运行时的缓存与调度

`miniruntime` 是一个小型推理运行时包，包含 `RuntimeConfig`、`KVCache`、`Scheduler`、`Request` 和 `Runtime`。现有实现能跑通基本流程，但缓存不会淘汰、调度忽略优先级。

请完成以下修改，并保持现有公开 API 与函数签名兼容：

1. `KVCache(capacity)`
   - 容量必须为正整数，否则抛出 `ValueError`。
   - 实现 **LRU** 淘汰：`get(key)` 命中时刷新该 key 的最近使用顺序；`put(key, value)` 在超容量时淘汰最久未使用的条目，并使 `evictions` 计数加 1。
   - `put` 更新已存在的 key 时不应触发淘汰，也不应增加 `evictions`。
   - `stats()` 返回 `hits`、`misses`、`evictions`、`size` 四个字段。
2. `Scheduler(max_batch_size)`
   - 每批优先选择 `priority` 更高的请求；相同优先级按提交顺序（稳定 FIFO）。
   - 每批最多 `max_batch_size` 个请求，已取出的请求不再出现。
   - 重复提交相同 `request_id` 继续抛出 `ValueError`；`pending_count()` 返回剩余请求数。
3. `Runtime`
   - 使用配置中的 `max_batch_size` 和 `cache_capacity` 组合上述组件；`step()` 返回 `(request_id, result)` 列表，`stats()` 暴露 pending、compute_calls 和 cache 统计。
   - 缓存命中时不得增加 `compute_calls`。

请运行现有测试并自行验证边界情况。不要修改测试文件。