# 本地 Coding Agent Bench

用途：在真实模型/服务到位之前，用轻量、可复现的仓库级任务评测我们提交的 Agent（Pi + InfiniLM + 适配层），并在真实模型到位后继续作为回归基线。

设计依据见 `../调研-对口开源项目与指标.md`。指标口径对齐 SWE-bench（F2P/P2P），资源口径对齐 SWE-rebench（token/时间）。任务领域与合同设计参考官方 Agent 项目 **InfiniCoder**（`InfiniTensor/InfiniCoder`）：`general`（常规多文件实现/修复）、`framework`（推理框架状态/缓存/调度/网络）、`operator`（算子数值与边界校验）。

## 目录

```
bench/
├── bench.py                 评测主程序（含 --validate-tasks 任务契约校验）
├── mock_agent.sh            自测用假 Agent（应用 mock_patch）
├── tasks/
│   ├── fix_divide/          修复函数实现错误
│   ├── add_clamp/           新增功能 + 跨模块导出
│   ├── compat_rename/       跨模块重命名 + 向后兼容
│   ├── empty_mean/          空输入边界条件
│   ├── optional_email/      可选字段兼容
│   ├── cross_module_edge/   跨模块定位 + 混合空白边界
│   ├── env_override_trap/   相似常量陷阱 + 环境变量覆盖
│   ├── operator_softmax/    [operator] 数值稳定 softmax（1D/2D、axis、校验、不可变）
│   ├── framework_runtime_cache/ [framework] LRU KV cache + 优先级调度 + Runtime 整合
│   ├── layered_config/      [general] 四层配置深合并 + 环境变量转换 + 校验
│   ├── api_cursor_pagination/ [general] 不透明游标分页 + 旧分页兼容
│   └── retry_policy/        [framework] 幂等方法重试 + 指数退避 + Retry-After
└── runs/<run_id>/           每次运行结果
    ├── results.json
    ├── report.md
    └── <task_id>/
        ├── repo/            复制出的仓库（Agent 在此工作）
        ├── task.md          给 Agent 的任务描述
        └── output/          agent.log / events.jsonl / token_ledger.json
```

每个任务包含：

- `repo/`：基线仓库（含可运行的 pytest 测试）
- `task.md`：自然语言需求，**只给 Agent 看**
- `hidden_tests/`：隐藏测试，**Agent 运行结束后才注入**，模拟组委会隐藏用例
- `task.json`：`domain` / `fail_to_pass` / `pass_to_pass` / `protected_tests`
- `mock_patch.diff`：仅用于 bench 自测

## 运行

任务契约自检（不依赖模型，必需先通过；基线 F2P 必须失败、P2P 必须通过，mock patch 必须全部通过）：

```bash
cd Agent赛道/bench
python3 bench.py --validate-tasks
```

整条评测链路自测：

```bash
python3 bench.py --self-test --expect-all-resolved
```

用真实 Agent 评测：

```bash
python3 bench.py \
  --agent-cmd '/abs/path/submission/run_agent.sh --repo-path {repo} --task-file {task} --output-dir {output}' \
  --run-id pi-infinilm-v1 \
  --timeout 600
```

`--agent-cmd` 中的占位符 `{repo}` / `{task}` / `{output}` 会被替换；Agent 也可以通过环境变量 `REPO_PATH` / `TASK_FILE` / `OUTPUT_DIR` / `TASK_ID` 获取同样的信息。可以用 `--only task_a,task_b` 只跑指定任务。

## 指标

| 指标 | 定义 |
|---|---|
| Resolve Rate（主） | `resolved / tasks`。resolved = agent 正常退出 + patch 非空（含新增未跟踪文件）+ F2P 全通过 + P2P 全通过 + 未改测试文件 |
| Compatibility Rate | P2P 全通过且未改测试文件的任务占比 |
| Empty patch rate | 没有任何代码改动的任务占比 |
| Agent error rate | 非零退出或超时的任务占比 |
| Tokens | 从 `token_ledger.json` 或 Pi `events.jsonl` 的 `usage` 读取；报告 total/mean/p50/p95 |
| Agent time | 每任务墙钟时间；报告 total/mean/p95 |

报告同时按领域（`general` / `framework` / `operator`）统计 Resolve Rate。F2P 对应赛题“功能完成情况”，P2P 对应“原有功能兼容性”，token/time 对应“推理资源开销”。

## 任务契约保障

`--validate-tasks` 自动检查每个任务：

1. 基线仓库（buggy/unimplemented）运行隐藏 F2P **必须失败**（防止隐藏测试没有真正测到需求）。
2. 基线仓库运行 P2P **必须通过**（防止任务一开始就破坏既有测试）。
3. 应用 `mock_patch.diff` 后 F2P、P2P 全部通过，且不修改 `protected_tests`。
4. patch 提取必须为非空，并同时识别 `git diff` 修改文件与新增未跟踪文件；patch 提取发生在隐藏测试注入之前。

> 已修复历史任务 `cross_module_edge` 的 P2P 基线测试（原测试要求多空格折叠，导致基线 P2P 失败）。

## 自测记录

- `runs/optimized-selftest`（12 任务，mock agent）：12/12 resolved，Compatibility 100%
- `runs/20261126T174510Z`（旧 3 任务，mock agent）：3/3 resolved，Compatibility 100%
- `runs/negative-noop`（`--agent-cmd 'true'`，空 patch）：0/3 resolved，empty patch rate 100%

## 已知边界

- 任务仍以 Python + pytest 为主，尚未覆盖 C++/CUDA/构建系统任务与真实大型仓库；需要后续从 InfiniLM 等仓库历史 issue 构造真实快照任务。
- 隐藏测试是任务作者写的，不等于组委会真实隐藏用例；结论只能作为回归信号，不能外推为正式成绩。
- 当前任务难度以中小型多模块为主；正式对比建议对关键任务跑 5 次并给置信区间（SWE-rebench 口径）。
