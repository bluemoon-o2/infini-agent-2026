# Bench 报告：qwen38-27b-a100-infinilm-mtp

生成时间：2026-12-17T17:10:27.627656+00:00

## 汇总

- Resolve Rate: **83.3%** (10/12)
- Compatibility Rate: **100.0%**
- Empty patch rate: 0.0%
- Agent error rate: 8.3%
- Tokens: total 53108, mean 4425.7, p50 3266.5, p95 8175.15
- Agent time: total 2141.86s, mean 178.49s, p95 320.18s

## 分领域

| 领域 | Resolved | 任务数 | Resolve Rate |
|---|---|---|---|
| framework | 3 | 3 | 100.0% |
| general | 7 | 8 | 87.5% |
| operator | 0 | 1 | 0.0% |

## 逐任务

| 任务 | 领域 | Resolved | F2P | P2P | 改测试 | patch 行数 | token | 耗时(s) | agent 退出码 |
|---|---|---|---|---|---|---|---|---|---|
| add_clamp | general | Y | Y | Y | N | 12 | 2891 | 106.651 | 0 |
| api_cursor_pagination | general | N | N | Y | N | 40 | 8300 | 420.083 | 124 |
| compat_rename | general | Y | Y | Y | N | 10 | 2892 | 140.145 | 0 |
| cross_module_edge | general | Y | Y | Y | N | 2 | 2902 | 170.866 | 0 |
| empty_mean | general | Y | Y | Y | N | 2 | 2781 | 195.445 | 0 |
| env_override_trap | framework | Y | Y | Y | N | 10 | 3396 | 158.049 | 0 |
| fix_divide | general | Y | Y | Y | N | 2 | 3137 | 135.472 | 0 |
| framework_runtime_cache | framework | Y | Y | Y | N | 24 | 5372 | 146.69 | 0 |
| layered_config | general | Y | Y | Y | N | 127 | 8073 | 238.441 | 0 |
| operator_softmax | operator | N | N | Y | N | 35 | 4508 | 163.057 | 0 |
| optional_email | general | Y | Y | Y | N | 8 | 2989 | 142.27 | 0 |
| retry_policy | framework | Y | Y | Y | N | 23 | 5867 | 124.686 | 0 |

## 失败详情

### api_cursor_pagination
- agent exit=124 timeout=True
- F2P exit=1 P2P exit=0
- test_files_modified=False patch_empty=False
```text
....F.                                                                   [100%]
=================================== FAILURES ===================================
____________________________ test_input_not_mutated ____________________________

    def test_input_not_mutated():
        items = [{"id": 1, "tags": ["a"]}, {"id": 2, "tags": ["b"]}]
        snapshot = copy.deepcopy(items)
        result = paginate(items, limit=1)
        result["items"][0]["tags"].append("x")
>       assert items == snapshot
E       AssertionError: assert [{'id': 1, 't...tags': ['b']}] == [{'id': 1, 't...tags': ['b']}]
E         
E         At index 0 diff: {'id': 1, 'tags': ['a', 'x']} != {'id': 1, 'tags': ['a']}
E         Use -v to get more diff

hidden_tests/test_hidden_pagination.py:54: AssertionError
=========================== short test summary info ============================
FAILED hidden_tests/test_hidden_pagination.py::test_input_not_mutated - Asser...
1 failed, 5 passed in 0.02s

```

### operator_softmax
- agent exit=0 timeout=False
- F2P exit=1 P2P exit=0
- test_files_modified=False patch_empty=False
```text
....F.                                                                   [100%]
=================================== FAILURES ===================================
________________________ test_empty_and_ragged_rejected ________________________

    def test_empty_and_ragged_rejected():
        with pytest.raises(ValueError):
            softmax([])
        with pytest.raises(ValueError):
            softmax([[]])
        with pytest.raises(ValueError):
            softmax([[1.0, 2.0], [3.0]])
        with pytest.raises(ValueError):
>           softmax([1.0, [2.0]])

hidden_tests/test_hidden_softmax.py:50: 
_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ 
miniops/softmax.py:25: in softmax
    return _softmax_1d(values)
           ^^^^^^^^^^^^^^^^^^^
miniops/softmax.py:15: in _softmax_1d
    exps = _stable_exp(slice_values)
           ^^^^^^^^^^^^^^^^^^^^^^^^^
_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ 

slice_values = [1.0, [2.0]]

    def _stable_exp(slice_values):
        """对一维切片做数值稳定的 exp（先减去最大值）。"""
>       m = max(slice_values)
            ^^^^^^^^^^^^^^^^^
E       TypeError: '>' not supported between instances of 'list' and 'float'

miniops/softmax.py:10: TypeError
=========================== short test summary info ============================
FAILED hidden_tests/test_hidden_softmax.py::test_empty_and_ragged_rejected - ...
1 failed, 5 passed in 0.02s

```

