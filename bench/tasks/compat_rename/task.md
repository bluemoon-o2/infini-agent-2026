# 任务：重命名函数并保持向后兼容

`core/stats.py` 中的 `legacy_sum` 是一个旧名称，现在希望统一改为 `sum_values`。

请完成重命名，同时**必须保持向后兼容**：

- `core.stats.sum_values` 可用
- 包顶层 `from core import sum_values` 可用
- 旧名称 `from core import legacy_sum` 与 `from core.stats import legacy_sum` 仍然可用且行为一致

现有调用方仍在使用旧名称，不允许破坏它们。请运行测试验证。
