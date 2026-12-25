# 任务：实现数值稳定的 softmax

`miniops` 是一个轻量算子包。当前 `miniops.softmax(values, axis=-1)` 只能粗略处理一维输入：遇到大数值会溢出，二维输入只返回第一行，而且没有完整校验输入。

请完善实现，保持 `from miniops import softmax` 导出不变：

1. 支持一维和二维的嵌套 list/tuple（矩形、非空），返回同形状的普通 list（tuple 输入也返回 list）。
2. 数值稳定：每个切片先减去该切片最大值再求 exp，避免 `math.exp` 溢出；结果各切片求和为 1。
3. 支持 `axis`：
   - 一维输入：`axis` 为 `-1` 或 `0`；
   - 二维输入：`axis` 为 `-1`/`1` 表示按行（最后一维），`axis` 为 `0`/`-2` 表示按列（第 0 维）；
   - 其他取值抛出 `ValueError`。
4. 输入为空、内层为空、锯齿状（ragged）或轴越界时抛出 `ValueError`。
5. 不得修改输入对象。

请运行现有测试并自行补充验证。不要修改测试文件。