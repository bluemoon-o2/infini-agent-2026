# Bench 报告：qwen38-27b-a100-infinilm-mtp-guard2

生成时间：2026-12-19T07:11:22.724123+00:00

## 汇总

- Resolve Rate: **91.7%** (11/12)
- Compatibility Rate: **100.0%**
- Empty patch rate: 0.0%
- Agent error rate: 0.0%
- Tokens: total 67931, mean 5660.9, p50 4622.5, p95 9888.1
- Agent time: total 2503.88s, mean 208.66s, p95 357.2s

## 分领域

| 领域 | Resolved | 任务数 | Resolve Rate |
|---|---|---|---|
| framework | 3 | 3 | 100.0% |
| general | 8 | 8 | 100.0% |
| operator | 0 | 1 | 0.0% |

## 逐任务

| 任务 | 领域 | Resolved | F2P | P2P | 改测试 | patch 行数 | token | 耗时(s) | agent 退出码 |
|---|---|---|---|---|---|---|---|---|---|
| add_clamp | general | Y | Y | Y | N | 12 | 4109 | 150.231 | 0 |
| api_cursor_pagination | general | Y | Y | Y | N | 49 | 7835 | 186.32 | 0 |
| compat_rename | general | Y | Y | Y | N | 10 | 4564 | 170.314 | 0 |
| cross_module_edge | general | Y | Y | Y | N | 2 | 3531 | 138.572 | 0 |
| empty_mean | general | Y | Y | Y | N | 4 | 3775 | 185.201 | 0 |
| env_override_trap | framework | Y | Y | Y | N | 10 | 4681 | 162.486 | 0 |
| fix_divide | general | Y | Y | Y | N | 2 | 3545 | 84.827 | 0 |
| framework_runtime_cache | framework | Y | Y | Y | N | 23 | 6334 | 199.359 | 0 |
| layered_config | general | Y | Y | Y | N | 136 | 11504 | 382.841 | 0 |
| operator_softmax | operator | N | N | Y | N | 39 | 8566 | 336.225 | 0 |
| optional_email | general | Y | Y | Y | N | 7 | 3558 | 234.857 | 0 |
| retry_policy | framework | Y | Y | Y | N | 20 | 5929 | 272.651 | 0 |

## 失败详情

### operator_softmax
- agent exit=0 timeout=False
- F2P exit=1 P2P exit=0
- test_files_modified=False patch_empty=False
```text
..F...                                                                   [100%]
=================================== FAILURES ===================================
__________________________ test_2d_columns_axis_zero ___________________________

    def test_2d_columns_axis_zero():
        data = [[1.0, 10.0], [2.0, 10.0]]
        out = softmax(data, axis=0)
        assert len(out) == 2
>       assert math.isclose(out[0][0] + out[1][0], 1.0, rel_tol=1e-9)
E       assert False
E        +  where False = <built-in function isclose>((0.2689414213699951 + 0.5), 1.0, rel_tol=1e-09)
E        +    where <built-in function isclose> = math.isclose

hidden_tests/test_hidden_softmax.py:29: AssertionError
=========================== short test summary info ============================
FAILED hidden_tests/test_hidden_softmax.py::test_2d_columns_axis_zero - asser...
1 failed, 5 passed in 0.05s

```

