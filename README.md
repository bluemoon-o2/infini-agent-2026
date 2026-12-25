# 2026 秋季启元人工智能大赛 · 智能体赛道（赛题一）

> 队伍：`tensorplay`（队长：张乐行 / `bluemoon-o2`）
> 赛题：智能体赛道 赛题一「仓库级自主功能开发智能体」
> 方案：**Pi 1.6.1 + 薄适配层（`harness_guard.js` / `verify.md`）+ 自编译 InfiniLM 0.17.0（含可选 Qwen3.8 内置 MTP 投机解码补丁）+ 自建 12 题仓库级 Benchmark**

## 仓库结构

- `submission/`：正式提交目录
  - `install.sh` / `start_model.sh` / `run_agent.sh`：赛题规定的三大统一运行脚本
  - `agent/harness_guard.js`：Pi 扩展（预算守卫、Write-vs-Edit、Read-before-Edit、窗口+周期+流式循环检测、观测落盘与透明裁剪、测试文件保护、文本工具调用修复、目录读取重定向）
  - `agent/events_to_log.py`：Pi JSON 事件流转 `agent.log` / `result.json` / `token_ledger.json`
  - `agent/render_config.py` & `config/models.json.template`：生成 OpenAI-compatible 模型配置
  - `prompts/verify.md`：精简验证契约系统提示（含形状/轴不变量要求）
  - `infinilm_build/`：InfiniLM 构建说明与 `qwen38_mtp.patch`（23 文件，1813 行）
  - `.env.example`：环境变量示例（不含任何真实密钥）
  - `TECH_REPORT.md`：技术报告
- `bench/`：自建 12 题仓库级评测集（F2P/P2P 隐藏验收）及 4 轮真实 A100 评测汇总（`results.json` / `report.md`）
- `tensorplay_智能体赛道_中期报告.pdf`：中期报告

## 实测结果（2×A100-PCIE-40GB，InfiniLM 0.17.0）

| Run ID | 配置 | Resolve | Compatibility | 超时 | Tokens mean | Agent time mean |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `qwen38-27b-a100-infinilm-full` | 无 MTP，旧 harness | 66.7% (8/12) | 91.7% | 2 | 5,710.9 | 253.11 s |
| `qwen38-27b-a100-infinilm-mtp` | MTP K=4 + harness v1 | 83.3% (10/12) | 100.0% | 1 | 4,425.7 | 178.49 s |
| `qwen38-27b-a100-infinilm-mtp-guard2` | MTP K=4 + guard2 | 91.7% (11/12) | 100.0% | 0 | 5,660.9 | 208.66 s |
| `qwen38-27b-a100-infinilm-nomtp-guard4` | 无 MTP + 形状/轴不变量提示（串行） | **100.0% (12/12)** | **100.0%** | **0** | 6,307.4 | **119.45 s** |

- 说明：MTP K=4 可选配置单流 512 tokens 实测 **59.8 tok/s**（无 MTP 基线 32.5 tok/s，+84%）；因第二轮多轮 tool-call 复测中观察到偶发解码卡死，`start_model.sh` 默认 `INFINILM_USE_MTP=0`，保留补丁与开关供后续定位修复与 A/B。

## 快速使用

```bash
# 1. 环境准备
bash submission/install.sh

# 2. 启动 InfiniLM OpenAI-compatible 服务
INFINILM_MODEL_PATH=/path/to/model INFINILM_TP=2 bash submission/start_model.sh

# 3. 执行单任务
bash submission/run_agent.sh \
  --repo-path /workspace/repo \
  --task-file /workspace/task.md \
  --output-dir /workspace/output
```

环境变量优先级高于本地 `.env.local`；本仓库不包含任何私有密钥或模型权重。
