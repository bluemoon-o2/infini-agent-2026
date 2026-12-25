# 任务：新增 clamp 工具函数

项目 `utils` 包目前只有 `double` 函数。请新增一个 `clamp(value, lo, hi)` 函数：

- 当 `value < lo` 时返回 `lo`
- 当 `value > hi` 时返回 `hi`
- 否则返回 `value`

要求把函数放在 `utils/math.py` 中，并从 `utils` 包顶层导出（`from utils import clamp` 必须可用），同时保持 `double` 的行为不变。请运行测试验证。
