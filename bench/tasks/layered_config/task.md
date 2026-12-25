# 任务：完善分层配置加载

`appcfg` 负责合并四层配置：默认值 < 配置文件 < 环境变量 < CLI 参数。当前实现是浅合并，缺少嵌套环境变量、类型转换与校验。

请完善 `load_config(cli=None, env=None, file_data=None)`，并保持包顶层导出与现有函数名不变：

1. 合并顺序：默认值 < `file_data` < `env` < `cli`；返回新对象，不得修改 `DEFAULTS`、`file_data`、`cli` 或 `env` 中的嵌套结构。
2. 嵌套字典**深合并**：例如 `file_data={"limits": {"timeout": 5}}` 时保留 `limits.max_batch` 的默认值；列表按整体替换，不做拼接。
3. 环境变量统一使用 `APP_` 前缀：
   - 顶层：`APP_HOST`、`APP_PORT`、`APP_DEBUG`、`APP_FEATURES`（逗号分隔字符串转 list，空字符串转 `[]`）；
   - 嵌套：`APP_LIMITS__MAX_BATCH`、`APP_LIMITS__TIMEOUT`（双下划线表示层级）；
   - 大小写不敏感地识别键名？不需要：按大写约定即可；未知 `APP_` 变量忽略。
4. 类型转换与校验：
   - `port` 为整数且在 1..65535，`limits.max_batch` 为正整数，`limits.timeout` 为正数（int/float 均可）；
   - `debug` 接受布尔值，环境变量/字符串接受 `true/1/yes/on` 与 `false/0/no/off`（大小写不敏感），其他值抛 `ValueError`；
   - 无法解析的整数或校验失败的最终配置抛 `ValueError`。
5. 现有默认值：`host="localhost"`, `port=8000`, `debug=False`, `limits={"max_batch": 8, "timeout": 30}`, `features=[]`。

请运行现有测试并自行验证。不要修改测试文件。