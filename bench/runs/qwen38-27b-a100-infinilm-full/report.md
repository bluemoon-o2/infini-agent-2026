# Bench 报告：qwen38-27b-a100-infinilm-full

生成时间：2026-12-17T15:17:01.897711+00:00

## 汇总

- Resolve Rate: **66.7%** (8/12)
- Compatibility Rate: **91.7%**
- Empty patch rate: 0.0%
- Agent error rate: 16.7%
- Tokens: total 68531, mean 5710.9, p50 4198.0, p95 8548.5
- Agent time: total 3037.31s, mean 253.11s, p95 420.09s

## 分领域

| 领域 | Resolved | 任务数 | Resolve Rate |
|---|---|---|---|
| framework | 2 | 3 | 66.7% |
| general | 6 | 8 | 75.0% |
| operator | 0 | 1 | 0.0% |

## 逐任务

| 任务 | 领域 | Resolved | F2P | P2P | 改测试 | patch 行数 | token | 耗时(s) | agent 退出码 |
|---|---|---|---|---|---|---|---|---|---|
| add_clamp | general | Y | Y | Y | N | 12 | 3818 | 172.93 | 0 |
| api_cursor_pagination | general | N | N | Y | N | 51 | 8373 | 265.24 | 0 |
| compat_rename | general | Y | Y | Y | N | 12 | 3847 | 134.551 | 0 |
| cross_module_edge | general | Y | Y | Y | N | 2 | 3446 | 122.858 | 0 |
| empty_mean | general | Y | Y | Y | N | 2 | 3423 | 197.821 | 0 |
| env_override_trap | framework | N | N | Y | N | 22 | 4487 | 283.737 | 0 |
| fix_divide | general | Y | Y | Y | N | 2 | 3909 | 155.621 | 0 |
| framework_runtime_cache | framework | Y | Y | Y | N | 25 | 8763 | 298.879 | 0 |
| layered_config | general | N | N | N | N | 173 | 8369 | 420.092 | 1 |
| operator_softmax | operator | N | N | Y | N | 46 | 8176 | 420.093 | 1 |
| optional_email | general | Y | Y | Y | N | 8 | 3744 | 325.352 | 0 |
| retry_policy | framework | Y | Y | Y | N | 25 | 8176 | 240.136 | 0 |

## 失败详情

### api_cursor_pagination
- agent exit=0 timeout=False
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

### env_override_trap
- agent exit=0 timeout=False
- F2P exit=1 P2P exit=0
- test_files_modified=False patch_empty=False
```text
..F.F                                                                    [100%]
=================================== FAILURES ===================================
______________________________ test_env_override _______________________________

monkeypatch = <_pytest.monkeypatch.MonkeyPatch object at 0x79e8b37f7490>

    def test_env_override(monkeypatch):
        monkeypatch.setenv("APP_TIMEOUT", "7")
>       assert get_timeout() == 7
E       assert 30 == 7
E        +  where 30 = get_timeout()

hidden_tests/test_hidden_env_override.py:17: AssertionError
______________________ test_env_override_zero_and_export _______________________

monkeypatch = <_pytest.monkeypatch.MonkeyPatch object at 0x79e8b36a5370>

    def test_env_override_zero_and_export(monkeypatch):
        from app import DEFAULT_TIMEOUT, get_timeout, request
    
        assert DEFAULT_TIMEOUT == 30
        monkeypatch.setenv("APP_TIMEOUT", "0")
>       assert get_timeout() == 0
E       assert 30 == 0
E        +  where 30 = <function get_timeout at 0x79e8b3696de0>()

hidden_tests/test_hidden_env_override.py:31: AssertionError
=========================== short test summary info ============================
FAILED hidden_tests/test_hidden_env_override.py::test_env_override - assert 3...
FAILED hidden_tests/test_hidden_env_override.py::test_env_override_zero_and_export
2 failed, 3 passed in 0.02s

```

### layered_config
- agent exit=1 timeout=False
- F2P exit=1 P2P exit=1
- test_files_modified=False patch_empty=False
```text
..F.F.                                                                   [100%]
=================================== FAILURES ===================================
_____________________ test_nested_env_and_features_parsing _____________________

    def test_nested_env_and_features_parsing():
        cfg = load_config(
            env={
                "APP_DEBUG": "yes",
                "APP_LIMITS__MAX_BATCH": "4",
                "APP_LIMITS__TIMEOUT": "12",
                "APP_FEATURES": "a,b , c",
            }
        )
>       assert cfg["debug"] is True
E       assert False is True

hidden_tests/test_hidden_config.py:33: AssertionError
____________________________ test_validation_errors ____________________________

    def test_validation_errors():
        with pytest.raises(ValueError):
            load_config(cli={"port": 0})
        with pytest.raises(ValueError):
            load_config(cli={"port": "bad"})
        with pytest.raises(ValueError):
            load_config(cli={"limits": {"max_batch": 0}})
>       with pytest.raises(ValueError):
             ^^^^^^^^^^^^^^^^^^^^^^^^^
E       Failed: DID NOT RAISE ValueError

hidden_tests/test_hidden_config.py:57: Failed
=========================== short test summary info ============================
FAILED hidden_tests/test_hidden_config.py::test_nested_env_and_features_parsing
FAILED hidden_tests/test_hidden_config.py::test_validation_errors - Failed: D...
2 failed, 4 passed in 0.02s

```

### operator_softmax
- agent exit=1 timeout=False
- F2P exit=1 P2P exit=0
- test_files_modified=False patch_empty=False
```text
max([values[r][c] for r in range(len(dims[0]))])
                                                             ^^^^^^^^^^^^
                for c in range(cols)
            ]
E           TypeError: object of type 'int' has no len()

miniops/softmax.py:31: TypeError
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
miniops/softmax.py:23: in softmax
    return _stable_softmax(values)
           ^^^^^^^^^^^^^^^^^^^^^^^
_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ 

slice = [1.0, [2.0]]

    def _stable_softmax(slice):
        """对一维切片做数值稳定的 softmax。"""
>       m = max(slice)
            ^^^^^^^^^^
E       TypeError: '>' not supported between instances of 'list' and 'float'

miniops/softmax.py:10: TypeError
=========================== short test summary info ============================
FAILED hidden_tests/test_hidden_softmax.py::test_2d_columns_axis_zero - TypeE...
FAILED hidden_tests/test_hidden_softmax.py::test_empty_and_ragged_rejected - ...
2 failed, 4 passed in 0.02s

```

