# Bench 报告：qwen38-27b-a100-infinilm-nomtp-guard4

生成时间：2026-12-19T08:46:48.023677+00:00

## 汇总

- Resolve Rate: **100.0%** (12/12)
- Compatibility Rate: **100.0%**
- Empty patch rate: 0.0%
- Agent error rate: 0.0%
- Tokens: total 75689, mean 6307.4, p50 5203.5, p95 11144.7
- Agent time: total 1433.41s, mean 119.45s, p95 333.11s

## 分领域

| 领域 | Resolved | 任务数 | Resolve Rate |
|---|---|---|---|
| framework | 3 | 3 | 100.0% |
| general | 8 | 8 | 100.0% |
| operator | 1 | 1 | 100.0% |

## 逐任务

| 任务 | 领域 | Resolved | F2P | P2P | 改测试 | patch 行数 | token | 耗时(s) | agent 退出码 |
|---|---|---|---|---|---|---|---|---|---|
| add_clamp | general | Y | Y | Y | N | 12 | 4375 | 48.347 | 0 |
| api_cursor_pagination | general | Y | Y | Y | N | 46 | 10503 | 394.395 | 0 |
| compat_rename | general | Y | Y | Y | N | 10 | 5217 | 68.014 | 0 |
| cross_module_edge | general | Y | Y | Y | N | 2 | 4018 | 43.118 | 0 |
| empty_mean | general | Y | Y | Y | N | 4 | 3829 | 41.976 | 0 |
| env_override_trap | framework | Y | Y | Y | N | 10 | 5190 | 71.573 | 0 |
| fix_divide | general | Y | Y | Y | N | 2 | 4017 | 35.77 | 0 |
| framework_runtime_cache | framework | Y | Y | Y | N | 19 | 6359 | 82.33 | 0 |
| layered_config | general | Y | Y | Y | N | 151 | 11929 | 282.969 | 0 |
| operator_softmax | operator | Y | Y | Y | N | 47 | 10181 | 235.844 | 0 |
| optional_email | general | Y | Y | Y | N | 8 | 3860 | 38.165 | 0 |
| retry_policy | framework | Y | Y | Y | N | 19 | 6211 | 90.908 | 0 |

## 失败详情

