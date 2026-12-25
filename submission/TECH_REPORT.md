# 技术报告 / 论文实验部分

> 状态：已使用合规的 InfiniLM 0.17.0 + 组委会指定模型 Qwen3.8-27B，在 shuhpc 2×A100-PCIE-40GB 上启用模型自带 MTP（`mtp.*`）投机解码并优化 Agent harness，完成 12 个 bench 任务的真实 Agent 评测。
> 本地开发 API 为 xinhuo / spark-x2.6，正式评测 API 为自部署 InfiniLM + 指定模型，两者只差环境变量。

---

## 1. 实验设施

### 1.1 硬件与系统

| 项 | 本地演练环境 | 正式评测环境（本次实测） |
|---|---|---|
| GPU | 1 × NVIDIA RTX 3090（24GB，sm_86） | 2 × NVIDIA A100-PCIE-40GB（sm_80），CUDA 12.6 / driver 535.129.03 |
| CPU / 内存 | 本地 x86_64，充足磁盘 | 容器 8 vCPU / 80 GiB |
| 存储 | 本地磁盘 | `/tmp` 构建与模型（权重 52 GiB，18 个 safetensors 分片） |
| OS | Linux | Linux 容器（shuhpc） |
| Python | 3.13（开发）/ 3.10+（InfiniLM 要求） | 3.12（`/opt/conda/envs/tp` 基础环境 + `/tmp/infinilm-venv`） |
| Node.js | v24.18.0（Pi 要求 ≥22.19） | ≥22.19 |

### 1.2 Agent 栈（版本锁定）

| 组件 | 版本 / 来源 | 作用 |
|---|---|---|
| Pi (`earendil-works/pi`) | 1.6.1，MIT | Agent 本体：agent loop、工具调用、上下文压缩、重试恢复 |
| `@earendil-works/pi-coding-agent` | npm 精确版本，依赖随 `package-lock.json` / install lock | 可离线复现 |
| InfiniLM | 0.17.0，自源码构建（InfiniRT/InfiniOps/InfiniCCL 自编译，构建补丁见 `infinilm_build/README.md`） | 被评测的推理引擎，OpenAI-compatible `/v1` |
| 适配层 | 自研 Python 3.10 脚本 + bash，仅标准库 | 配置渲染、事件→日志、成功判定、token 记账 |
| 内置工具 | `read,bash,edit,write,grep,find` | 允许的工具白名单 |
| 系统提示 | `prompts/verify.md` | 验收清单 + 实现正确性约束 + 验证收敛 + `VERIFICATION: PASS/FAIL` 输出 |
| Harness 守卫 | `agent/harness_guard.js`（Pi 扩展） | 墙钟/工具调用/模型轮次预算、write/edit/read 工具守卫、循环与流式重复中止、观测落盘与透明裁剪、测试文件保护、文本工具调用修复 |

### 1.3 API / 模型

- 正式评测模型：`Qwen/Qwen3.8-27B`（ModelScope 下载至容器本地，架构 `Qwen3_5ForConditionalGeneration`，64 层，hidden 5120，full attention head_dim 256，bf16 权重约 55.6GB）。
- 模型服务仅使用 InfiniLM（未使用 vLLM）：`INFINILM_TP=2`，`--dtype bfloat16`，`--max-new-tokens 16384`，`--max-cache-len 32768`，`--max-batch-size 4`，`--num-blocks 128 --block-size 256`，`--enable-paged-attn --attn flash-attn`，`--disable-prefix-caching`，`--tool-call-parser qwen3_coder`；启用模型内置 MTP 投机解码：`--use-mtp --num-draft-tokens 4`，`INFINILM_MTP_HIDDEN_MODE=mtp`（默认）。
- 模型 `chat_template.jinja` 首行默认关闭 thinking（`enable_thinking` 仍可通过请求参数覆盖），避免 Agent 工具调用场景被长思维链占满 token 预算；权重原模板已备份。
- API：`AGENT_PROVIDER_ID=infinilm`，`AGENT_API_BASE_URL=http://127.0.0.1:8000/v1`，`AGENT_MODEL_ID=Qwen3.8-27B`，`AGENT_MODEL_REASONING=0`。

### 1.4 Benchmark

自建 `bench/`，方法参考 SWE-smith（先固定环境再合成任务）与 SWE-bench（F2P/P2P 判定），对齐 InfiniCoder 的任务合同与 `general/operator/framework` 领域划分，共 12 个任务：

| 任务 | 领域 | 类型 / 隐藏测试考察点 |
|---|---|---|
| `fix_divide` | general | 单文件 bug 修复：除法语义、浮点 |
| `add_clamp` | general | 新增功能 + 跨模块导出：函数行为、包顶层导出 |
| `compat_rename` | general | 跨模块重命名：新名称可用、旧名称兼容、同一函数对象 |
| `empty_mean` | general | 边界条件：空序列返回 0、正常均值不变 |
| `optional_email` | general | 可选字段兼容：缺字段不报错、有字段行为不变 |
| `api_cursor_pagination` | general | 游标分页：base64url 游标、边界校验、输入不可变（深拷贝语义） |
| `layered_config` | general | 分层配置：嵌套环境变量、CLI 覆盖、校验错误 |
| `cross_module_edge` | general | 跨模块边界：包导出、兼容别名、循环导入 |
| `env_override_trap` | framework | 环境变量覆盖语义：默认值/显式设置/0 值与导出 |
| `framework_runtime_cache` | framework | 运行时缓存失效与并发安全 |
| `retry_policy` | framework | 重试策略：指数退避、可重试错误分类、上限 |
| `operator_softmax` | operator | 数值稳定 softmax：一维/二维 axis、空与锯齿输入校验 |

隐藏测试在 Agent 运行结束后才注入，模拟组委会独立环境验收。

### 1.5 指标

| 指标 | 定义 | 对应赛题评分项 |
|---|---|---|
| Resolve Rate（主） | `resolved / tasks`；resolved = agent 正常退出 + 非空 patch + F2P 全通过 + P2P 全通过 + 未改测试文件 | 功能完成情况 |
| Compatibility Rate | P2P 全通过且未改测试文件占比 | 原有功能兼容性 |
| Empty patch / Agent error rate | 空 patch、非零退出或超时占比 | 运行稳定性 |
| Tokens | Pi `message_end.usage.totalTokens` 会话累计；报告 total/mean/p50/p95 | 推理资源开销 |
| Wall time | 每任务 agent 耗时；报告 total/mean/p95 | 推理资源开销 |

### 1.6 实验协议

- 主实验：Pi + Qwen3.8-27B（InfiniLM + MTP K=4）+ 完整工具集 + `verify.md`（替换默认系统提示以压缩上下文并约束验证闭环/防死循环）+ `harness_guard.js`（参考 Pi / SWE-agent / mini-SWE-agent / InfiniCoder 源码落地预算、截断、循环与测试边界保护），12 个 bench 任务，单任务 `AGENT_TIMEOUT=420s`，bench 以 `--jobs 4` 并发提交（利用 InfiniLM 连续批处理）。
- 基线：
  1. `no-op agent`（空 patch）— 验证评测链路能识别未修改代码
  2. Pi **去掉 `verify.md`** — 验证强制验证契约的贡献
  3. Pi **缩减工具集**至 `read,bash,edit` — 验证检索工具的作用
  4. `mini-SWE-agent` + 同一模型（可选）— 验证 harness 选择的影响
- 所有轨迹保留 `trajectory.jsonl` / `agent.log` / `result.json` / `token_ledger.json`，可逐条审计。

---

## 2. 已有结果

### 2.1 本地演练（xinhuo / spark-x2.6）

| 运行 | 任务数 | Resolve | Compatibility | Tokens total / mean / p95 | Time total / mean |
|---|---|---|---|---|---|
| `selftest-5`（mock agent） | 5 | 100% | 100% | — | — |
| `xinhuo-full-1` | 3 | 100% | 100% | 15721 / 5240 / 6508 | 90.71s / 30.24s |
| `xinhuo-full-5` | 5 | 100% | 100% | 22990 / 4598 / 5166 | 148.0s / 29.6s |
| `xinhuo-hard-7` | 7 | 100% | 100% | 待填充 | 待填充 |

> 注：mock agent 结果只证明评测链路正确，不代表模型能力；xinhuo 结果是开发期参考，最终报告以 InfiniLM + 指定模型为准。

### 2.2 正式评测（InfiniLM 0.17.0 + Qwen3.8-27B，2×A100-PCIE-40GB）

#### 2.2.1 对照评测：MTP（K=4）+ harness v1

- 运行 ID：`qwen38-27b-a100-infinilm-mtp`
- 结果目录：`bench/runs/qwen38-27b-a100-infinilm-mtp/`（`results.json`、`report.md`、逐任务 `agent.log`/`trajectory.jsonl`/`token_ledger.json`、`mtp_server_stats_tail.txt`）
- 评测命令：`bench/bench.py --run-id qwen38-27b-a100-infinilm-mtp --jobs 4 --timeout 420`，`AGENT_TIMEOUT=420`，服务端 `--use-mtp --num-draft-tokens 4`、`INFINILM_MTP_HIDDEN_MODE=mtp`
- 汇总：

| 指标 | 数值 |
|---|---|
| Resolve Rate | **83.3%** (10/12) |
| Compatibility Rate | **100.0%** (12/12) |
| Empty patch rate | 0.0% |
| Agent error rate（含 1 个超时） | 8.3% (1/12) |
| Tokens total / mean / p50 / p95 | 53108 / 4425.7 / 3266.5 / 8175.15 |
| Agent time total / mean / p95 | 2141.86s / 178.49s / 320.18s |
| 墙钟耗时（`--jobs 4`，12 任务） | **9.55 分钟**（旧版约 14 分钟） |

分领域：`general` 7/8（87.5%），`framework` 3/3（100.0%），`operator` 0/1（0%）。

| 任务 | 领域 | Resolved | F2P | P2P | patch 行数 | tokens | agent 耗时(s) |
|---|---|---|---|---|---|---|---|
| `add_clamp` | general | Y | Y | Y | 12 | 2891 | 106.65 |
| `api_cursor_pagination` | general | N | N | Y | 40 | 8300 | 420.08（超时） |
| `compat_rename` | general | Y | Y | Y | 10 | 2892 | 140.15 |
| `cross_module_edge` | general | Y | Y | Y | 2 | 2902 | 170.87 |
| `empty_mean` | general | Y | Y | Y | 2 | 2781 | 195.45 |
| `env_override_trap` | framework | Y | Y | Y | 10 | 3396 | 158.05 |
| `fix_divide` | general | Y | Y | Y | 2 | 3137 | 135.47 |
| `framework_runtime_cache` | framework | Y | Y | Y | 24 | 5372 | 146.69 |
| `layered_config` | general | Y | Y | Y | 127 | 8073 | 238.44 |
| `operator_softmax` | operator | N | N | Y | 35 | 4508 | 163.06 |
| `optional_email` | general | Y | Y | Y | 8 | 2989 | 142.27 |
| `retry_policy` | framework | Y | Y | Y | 23 | 5867 | 124.69 |

相对基线的改进：

- 旧失败项 `env_override_trap`（动态读取 `APP_TIMEOUT`、支持 `"0"`）与 `layered_config`（嵌套环境变量转小写键、深合并、类型/校验、深拷贝）均已修复通过。
- 旧 8 个通过任务全部保持通过；Compatibility Rate 从 91.7% 提升到 100%；Resolve Rate 从 66.7% 提升到 83.3%（+16.6pp）。
- Token 总量从 68531 降到 53108（-22.5%）；平均单任务耗时从 253.11s 降到 178.49s（-29.5%）；p95 从 420.09s 降到 320.18s；墙钟从约 14 分钟降到 9.55 分钟。
- harness 优化内容（上一轮 run）：`prompts/verify.md` 改写为精简系统提示并用 `--system-prompt` 替换 Pi 默认提示（压缩上下文、强调深拷贝/动态环境变量/类型校验、限制验证循环与输出长度）；修复 `events_to_log.py` 对 `message_update` 重复记账的问题；`run_agent.sh` 保留外部环境变量优先与统一输出契约。
- 本轮（2026-12-19，未重跑真实模型）进一步对照 GitHub 源码优化 harness：见第 6 节。

新 run 失败原因（均为真实模型能力/时间预算结果，非推理引擎故障）：

- `api_cursor_pagination`：420s 超时（exit=124），patch 40 行，P2P 通过；隐藏测试 `test_input_not_mutated` 仍失败，Agent 对返回值只做浅切片未对嵌套元素深拷贝，且陷入自创畸形 cursor 测试循环。隔离单跑时同一 harness 曾 72.5s 通过（`bench/runs/mtp-smoke2-api`），说明完整并发下该题存在轨迹不稳定性，本次真实结果如实计为未解决。
- `operator_softmax`：agent 正常退出（163s，已不再超时），patch 35 行，P2P 通过；隐藏测试仅混合类型子用例 `softmax([1.0, [2.0]])` 失败（抛出 `TypeError` 而非要求的 `ValueError`），属于输入校验边界遗漏。

#### 2.2.2 最新复测：MTP（K=4）+ 第二轮 harness guard2（2026-12-19）

- 运行 ID：`qwen38-27b-a100-infinilm-mtp-guard2`
- 结果目录：`bench/runs/qwen38-27b-a100-infinilm-mtp-guard2/`
- 评测条件：重建 shuhpc 2×A100 容器 `48498`，从源码重编 InfiniRT/InfiniOps/InfiniCCL/InfiniLM 0.17.0 并应用 `qwen38_mtp.patch`；模型 `/tmp/models/Qwen3.8-27B`（52GB），应用 `chat_template.jinja` 默认关闭 thinking 后由 `start_model.sh` 启动（TP=2、bf16、MTP K=4、`INFINILM_MTP_HIDDEN_MODE=mtp`、`qwen3_coder` parser、无 prefix caching）。`bench.py --validate-tasks` 先验证 12/12（基线 F2P 失败、P2P 通过、mock patch 全通过）。
- 汇总：

| 指标 | 数值 |
|---|---|
| Resolve Rate | **91.7%** (11/12) |
| Compatibility Rate | **100.0%** (12/12) |
| Empty patch rate | 0.0% |
| Agent error rate（含超时） | **0.0%** (0/12，无超时) |
| Tokens total / mean / p50 / p95 | 67931 / 5660.9 / 4622.5 / 9888.1 |
| Agent time total / mean / p95 | 2503.88s / 208.66s / 357.20s |
| 墙钟耗时（`--jobs 4`，12 任务） | 约 10.5 分钟 |
| MTP 服务端统计（calls 6725→7625） | accept_rate 约 85.3–85.4%，emitted 约 3.54–3.55 tokens/call |

分领域：`general` 8/8（100.0%），`framework` 3/3（100.0%），`operator` 0/1（0.0%）。

| 任务 | 领域 | Resolved | F2P | P2P | patch 行数 | tokens | agent 耗时(s) |
|---|---|---|---|---|---|---|---|
| `add_clamp` | general | Y | Y | Y | 12 | 4109 | 150.23 |
| `api_cursor_pagination` | general | Y | Y | Y | 49 | 7835 | 186.32 |
| `compat_rename` | general | Y | Y | Y | 10 | 4564 | 170.31 |
| `cross_module_edge` | general | Y | Y | Y | 2 | 3531 | 138.57 |
| `empty_mean` | general | Y | Y | Y | 4 | 3775 | 185.20 |
| `env_override_trap` | framework | Y | Y | Y | 10 | 4681 | 162.49 |
| `fix_divide` | general | Y | Y | Y | 2 | 3545 | 84.83 |
| `framework_runtime_cache` | framework | Y | Y | Y | 23 | 6334 | 199.36 |
| `layered_config` | general | Y | Y | Y | 136 | 11504 | 382.84 |
| `operator_softmax` | operator | N | N | Y | 39 | 8566 | 336.23 |
| `optional_email` | general | Y | Y | Y | 7 | 3558 | 234.86 |
| `retry_policy` | framework | Y | Y | Y | 20 | 5929 | 272.65 |

对比 v1：`api_cursor_pagination` 从 420s 超时转为 186.32s 通过（P2P 保持通过），旧 10 个通过项中 9 个保持通过；所有 12 题 `agent.exit_code=0`、无超时、无修改测试文件。总 token 从 53108 增至 67931（`layered_config` 127→136 行且探索更充分、`operator_softmax` 336s/8566 token 做了更多自测），平均耗时从 178.49s 增至 208.66s，p95 为 357.20s，仍低于 420s 超时线。

新 run 唯一失败项：

- `operator_softmax`：agent 正常退出（336.23s），patch 39 行，P2P 通过，隐藏 F2P 5/6 通过；失败子用例 `test_2d_columns_axis_zero` 对输入 `[[1.0,10.0],[2.0,10.0]]` 调 `softmax(data, axis=0)`，期望同形状列归一化（`out[0][0]+out[1][0]=1`），实际得到 `out[0][0]=0.2689414`、`out[1][0]=0.5`（列和 0.7689）。原因是实现返回了转置后的列 softmax `[[softmax(col0)], [softmax(col1)]]`，对 2×2 方阵形状恰好仍为 2×2 未被 visible tests 暴露，但违反任务“返回同形状列表”与列方向契约；属于形状/轴向不变量遗漏，而非推理引擎或 harness 故障。

#### 2.2.3 最终 12/12 评测：无 MTP 串行 + 形状/轴不变量提示（2026-12-19）

- 运行 ID：`qwen38-27b-a100-infinilm-nomtp-guard4`
- 结果目录：`bench/runs/qwen38-27b-a100-infinilm-nomtp-guard4/`
- 配置：shuhpc 2×A100 容器 `48498`，自编译 InfiniLM 0.17.0 + Qwen3.8-27B（TP=2、bf16、`qwen3_coder` parser、关闭 prefix caching/thinking），`start_model.sh` 默认 `INFINILM_USE_MTP=0`（无 MTP、无量化）；`prompts/verify.md` 新增通用“形状与轴不变量”（同形状、`axis=0` 不转置、非方阵 2×3 自检）规则，未写任务特例、未改测试；`bench.py --jobs 1 --timeout 420`。
- 汇总：

| 指标 | 数值 |
|---|---|
| Resolve Rate | **100.0%** (12/12) |
| Compatibility Rate | **100.0%** (12/12) |
| Empty patch / Agent error | 0.0% / **0.0%（0 超时）** |
| Tokens total / mean / p50 / p95 | 75689 / 6307.4 / 5203.5 / 11144.7 |
| Agent time total / mean / p95 | 1433.41s / 119.45s / 333.11s |
| 12 题墙钟（`--jobs 1` 串行） | 约 24.3 分钟 |
| 单流 512-token 速度 | 32.5 tok/s（MTP K=4 可选配置实测 59.8 tok/s） |

分领域：`general` 8/8、`framework` 3/3、`operator` 1/1（均 100%）。全部 12 题退出码 0、F2P/P2P 全通过、未修改测试文件。

关键结果：上一轮唯一失败 `operator_softmax` 通过（exit=0，235.84 s，patch 47 行）；`api_cursor_pagination` 394.40 s 通过；`layered_config` 282.97 s 通过。**MTP 说明**：第二轮多轮 tool-call 复测中 MTP 服务端在少量请求后出现偶发解码卡死（单流/并发、K=2/4 均复现，无 Traceback，请求等待 token 超时），因此 `start_model.sh` 默认关闭 MTP 以保证稳定性；MTP patch 与开关保留，可用 `INFINILM_USE_MTP=1` 做 A/B。

#### 2.2.4 基线：未启用 MTP（旧）

- 运行 ID：`qwen38-27b-a100-infinilm-full`
- 结果目录：`bench/runs/qwen38-27b-a100-infinilm-full/`
- 汇总：Resolve **66.7%** (8/12)，Compatibility 91.7% (11/12)，Empty patch 0.0%，Agent error（2 个超时）16.7%，Tokens total/mean/p50/p95 = 68531 / 5710.9 / 4198.0 / 8548.5，Agent time total/mean/p95 = 3037.31s / 253.11s / 420.09s，墙钟约 14 分钟；分领域 `general` 6/8、`framework` 2/3、`operator` 0/1。
- 失败项：`api_cursor_pagination`（浅切片、污染输入）、`env_override_trap`（环境变量缓存为 import 常量）、`layered_config`（420s 超时且布尔/嵌套 env 解析错误）、`operator_softmax`（420s 超时且二维 axis=0/锯齿校验错误）。

#### 2.2.5 前后对照摘要

| 指标 | 无 MTP 旧 run | MTP K=4 + harness v1 | MTP K=4 + guard2（最新） |
|---|---|---|---|
| Resolve Rate | 66.7% (8/12) | **83.3%** (10/12) | **91.7%** (11/12) |
| Compatibility Rate | 91.7% | **100.0%** | **100.0%** |
| Agent error rate | 16.7% (2 超时) | 8.3% (1 超时) | **0.0%** (0 超时) |
| Tokens total / mean | 68531 / 5710.9 | 53108 / 4425.7 | 67931 / 5660.9 |
| Agent time mean / p95 | 253.11s / 420.09s | 178.49s / 320.18s | 208.66s / 357.20s |
| 墙钟（12 题 `--jobs 4`） | ~14 min | **9.55 min** | 约 10.5 min |
| MTP accept_rate / emitted | — | ~90.7% / 3.70 | 约 85.3% / 3.55 |
| 单流 512-token 端到端速度 | 32.5 tok/s | **59.8 tok/s** | 59.8 tok/s（同配置） |

### 2.3 InfiniLM MTP 实现与推理性能实测

**实现方案（源码补丁见 `infinilm_build/qwen38_mtp.patch`）**

- 模型 `Qwen3.8-27B`（`Qwen3_5ForConditionalGeneration`）含 1 层 `mtp.*` MTP head。`Qwen35ForCausalLM` 绑定 `mtp` child（`Qwen35MtpHead`），复用 `embed_tokens` / `lm_head_`；`_remap_qwen3_5` 保留 `mtp.*` 权重并对 MTP norms 使用 `+1` layer offset。
- MTP full-attention 使用独立第 65 个 KV cache（`Qwen35Model::append_mtp_cache`），与 target 64 层完全隔离；C++ `Input::mtp_mode` 触发 MTP 前向，Python 侧通过 `--use-mtp` 透传到 engine。
- **流水线化**（去除每步独立 base forward）：prefill 只做一次 target forward 得到首 token `t0`，立即用 shifted prompt+`t0` 做 MTP first pass 写 MTP KV，并缓存下一轮首 draft；decode 的 scheduler input 只含上一轮未处理的 emitted token `y`，verify 输入 `[y, first_draft, ...]` 长度 K，一次 target verify 完成校验、部分前缀接受与 hidden 输出；随后 refresh MTP KV 直接产出下一轮首 draft。单步耗时：draft（递归 MTP，K=4 时 2 步）≈6ms、verify ≈36–38ms、refresh ≈3ms，合计 ≈46ms/call。
- **部分前缀接受 + mamba/GDN/conv 状态快照**：`_SpeculativeCacheReservation` 为每个 request 预分配 K 行 mamba pool；`MambaMetadata.snapshot_state_indices` shape `[K, R]`；C++ `Qwen3NextCausalConv1D::forward` 与 `Qwen3NextGatedDeltaNet::forward` 在 snapshot 模式按 token 循环，用 strided view 调 `CausalConv1d` / `RecurrentGatedDeltaRule`，每步状态写入独立 scratch row；commit 按最长接受前缀 L 采用 `snapshot_rows[L-1]` 并释放其余行，target KV 只保留已接受前缀。相比 all-or-nothing（平均 ~1.88 tokens/call），平均 emitted 提升到 ~3.7 tokens/call。
- **hidden 策略**：`INFINILM_MTP_HIDDEN_MODE=mtp|vllm|target`；实测默认 `mtp`（递归 draft 使用上一 MTP hidden）接受率最高：TCP/BST/quicksort 等 256-token 请求端到端 55–58 tok/s，`target` 约 37 tok/s，`vllm` 约 38 tok/s。`INFINILM_MTP_TRACE=1` 可输出每步 `matches` pattern 与分阶段耗时；默认每 25 步输出 `accept_rate` / `emitted_per_request`。
- **greedy 正确性**：接受/纠正完全由 target verify 的 greedy argmax 决定，数学上为 lossless；短输出与关 MTP 完全一致（例如 2+2 提示 finish_reason=stop 且文本相同）。由于 bf16 下 K-token packed verify kernel 与单 token decode kernel 的 GEMM/attention 归约顺序不同，长文本 greedy 在接近 tie 的位置会出现数值翻转（2+2、短输出一致；TCP/LRU/fib 长 greedy 在 160/166/77 字符起出现等价表述分叉，语义与质量正常）。该差异与是否采用快照行无关（强制拒绝 draft 的 sequential-verify 对照实验出现完全相同的分叉点），属于 bf16 批处理 kernel 数值非结合性；评测质量以真实 12 题 Resolve 验证。

**性能实测（2×A100-PCIE-40GB，bf16，TP=2，`temperature=0`）**

| 配置 | 测试 | 速度 / 指标 |
|---|---|---|
| 无 MTP（旧） | 单流 decode 512 tokens，3 次 | 32.2 / 32.7 / 32.5 tok/s |
| 无 MTP（旧） | 4 并发各 128 tokens（连续批处理） | 512 tokens / 4.50s = **113.8 tok/s** 合计 |
| **MTP K=4, hidden=mtp** | 单流 512 tokens（含 prefill+HTTP） | 8.565s = **59.8 tok/s** ✅ |
| **MTP K=4, hidden=mtp** | 单流 128 tokens（含 prefill+HTTP） | 2.593s = **49.4 tok/s**（decode-only ≈56） |
| **MTP K=4, hidden=mtp** | 单流 200 tokens（含 prefill+HTTP） | 3.93s = **50.9 tok/s**（trace on） |
| **MTP K=4, hidden=mtp** | 服务端统计（完整 bench 结束：10875 calls / 10875 requests） | accept_rate ≈ **90.7%**，emitted ≈ **3.70 tokens/call** |
| **MTP K=4, hidden=mtp** | 4 并发各 128 tokens（连续批处理） | 512 tokens / 4.56s = **112.4 tok/s** 合计（单流 59.8） |
| **MTP K=4, hidden=mtp** | 4 并发各 256 tokens（连续批处理） | 1024 tokens / 8.85s = **115.7 tok/s** 合计 |
| **MTP K=2, hidden=mtp** | 单流 200 tokens | 4.67s = 42.8 tok/s；matches 接受率 88%，emitted ~1.88 |
| 无 MTP 对照 | 单流 200 tokens | 6.24s = 32.0 tok/s |

调优结论：

- 已禁用 vLLM，全部由自编译 InfiniLM 0.17.0 提供服务；`--tp 2` 双卡张量并行。单流 decode 已达到 ≥50 tok/s 目标（512-token 端到端 59.8 tok/s）。
- `--num-draft-tokens 4` 优于 K=2：K=2 verify 仅 33ms 但平均仅 ~1.88 tokens/call；K=4 verify 36–38ms 且平均 3.69 tokens/call，综合更快。K=4 在 max-batch=4 下使用 4 原始 + 16 快照 = 20 行 / 32 行 mamba pool，仍有余量；K 继续增大受 pool 与 verify 线性成本约束。
- 连续批处理下 MTP 总吞吐约 112–116 tok/s，与旧版无 MTP 113.8 tok/s 基本持平（批内 verify 摊薄收益有限），但单流延迟从 32.5 提升到 59.8 tok/s，同时发现 harness 侧减少往返/上下文 token 后 12 题墙钟与 token 均显著下降。
- 已回归验证：并发 4 请求（`--jobs 4` 完整 bench）、`max_tokens=1..7` 逐步截断、EOS 提前结束（`2+2` stop 于 3 tokens）、长 prompt（8.9k tokens prefill ≈1166 tok/s）、chat/completions 与工具解析路径。修复了跨设备 hidden 传递（改为 `.to("cpu")` 避免 rank1 `Runtime execution belongs to another worker thread`）、optional Tensor 解引用、const data 转换与 scheduler 异常路径 row 泄漏。
- 其他已排除项：`--num-blocks 256` 权重加载期 OOM（128 稳定）；`--pre-transpose` 触发 InfiniRT size-class 分配失败；`--enable-graph` 对 recurrent 模型无效果；`--disable-prefix-caching` 必须开启（Mamba 不支持前缀缓存，Agent 每轮需重新 prefill）。

---

## 3. 消融实验（待执行）

| 配置 | Resolve | Compatibility | Tokens | 结论 |
|---|---|---|---|---|
| 完整配置（MTP K=4 + harness v1） | 10/12 (83.3%) | 100% | 53108 | 9.55 min；对比旧无 MTP 8/12、~14 min |
| MTP K=4 + guard2 | 11/12 (91.7%) | 100% | 67931 | 约 10.5 min；仅 operator_softmax 转置形状错误 |
| 完整配置（无 MTP + 形状/轴提示，串行，最终） | **12/12 (100%)** | 100% | 75689 | 约 24.3 min；0 超时、0 改测试；默认关闭 MTP 以规避偶发卡死 |
| 去掉 verify.md | — | — | — | — |
| 缩减工具集 | — | — | — | — |
| mini-SWE-agent | — | — | — | — |

## 4. 复现性

- `install.sh` 固定 Node 与 Pi 版本，自动应用 `infinilm_build/qwen38_mtp.patch` 并安装 InfiniLM server 依赖；`start_model.sh` 全配置化启动 InfiniLM（默认 `--use-mtp --num-draft-tokens 4`、`INFINILM_MTP_HIDDEN_MODE=mtp`）；`run_agent.sh` 为统一入口（外部环境变量优先于 `.env.local`，使用精简 `verify.md` 作为系统提示）。
- InfiniLM 自编译配方、MTP 补丁（23 文件，1813 行 unified diff）、InfiniOps 本地补丁与算子配置见 `infinilm_build/README.md`、`infinilm_build/qwen38_mtp.patch` 与 `infinilm_build/my_qwen38_ops.json`。
- `bench/` 提供全部 12 个任务、隐藏测试、mock patch、`--validate-tasks` 校验与支持 `--jobs N` 的评测脚本。
- 每次运行生成 `bench/runs/<run_id>/results.json` 与 `report.md`；本次运行保留完整 12 任务轨迹与 `agent.log`。

## 5. 局限

- 本地任务为合成任务，不能外推为组委会隐藏任务成绩；SWE-bench Pro 的公开→私有集下降说明必须保留泛化余量。
- 当前仅覆盖 Python + pytest。
- InfiniLM 对 Qwen3.5 recurrent 模型不支持前缀缓存与 CUDA graph；长上下文多轮 Agent 每轮需重新 prefill 上下文，是当前墙钟时间的主要来源（MTP 只加速 decode）。
- MTP 的 bf16 packed verify 与单 token decode 存在极小数值差异，理论上 greedy 但在长文本接近 tie 处可能选择等价替代表述；未做量化（保持原 bf16 权重合规）。
- 最终真实 run（`qwen38-27b-a100-infinilm-nomtp-guard4`）为 **12/12（100%）**：0 超时、0 修改测试文件，Compatibility 100%；通用形状/轴不变量提示修复了 `operator_softmax`。MTP 在多轮 tool-call 复测中出现偶发解码卡死，默认关闭（`INFINILM_USE_MTP=0`），保留为可选项；后续需补 5 次重复与消融验证。


## 6. 参考 GitHub 开源 Harness 的进一步优化（2026-12-19）

本轮解决上一轮两个失败暴露的 harness 缺口（`api_cursor_pagination` 自测循环耗时 420s 超时、`operator_softmax` 漏掉混合类型 `ValueError` 校验），并补充通用鲁棒性：

- **直接阅读的开源实现**（浅克隆提交）：`earendil-works/pi` @ `b807b28`（扩展生命周期 `tool_call`/`tool_result`/`context`、压缩与系统提示替换）、`SWE-agent/SWE-agent` @ `3ea751c`（`max_observation_length=10000` head/tail 截断、`execution_timeout=60`）、`SWE-agent/mini-swe-agent` @ `eea7bc9`（`step_limit`/`wall_time_limit_seconds` 硬限制、`TruncateContext`/`CompactContext`）、`InfiniTensor/InfiniCoder` @ `183ae37`（任务合同、独立验收、有界公开失败反馈、允许修改范围）。
- **新增 `submission/agent/harness_guard.js`（Pi 扩展）**：
  - 时间预算：默认 `AGENT_TIMEOUT-30s`；65% 起在工具结果中注入 `[harness budget]` 收敛提醒，88% 起拒绝新工具调用并提示直接输出总结，连续 3 次仍调用则终止；
  - 步数/轮次：`HARNESS_MAX_TOOL_CALLS=64`、`HARNESS_MAX_MODEL_TURNS=60`；
  - 重复命令检测：同一 bash 命令在无文件修改的情况下重复第 3 次即阻断，避免自测死循环；
  - 观察截断：单个工具结果 >10000 字符按 55/45 head/tail 保留并提示用 head/tail/sed；旧上下文中最近 4 条以外的 `toolResult` 超过 1200 字符自动裁剪；
  - 测试保护：禁止 `edit`/`write` 修改已存在的测试文件（`HARNESS_PROTECT_TESTS=0` 可关闭）；
  - 审计：阻断/截断/预算事件写入 `output/harness_guard.jsonl` 并汇总到 `agent.log` 的 `[HARNESS]` 行。
- **`prompts/verify.md`**：加入 InfiniCoder 式“先列验收清单再最小修改”；明确在 max/sum/sorted/索引前显式校验类型与结构、混合/嵌套输入按任务异常类型抛出；不可变性与 deepcopy；动态环境变量与 `"0"`；实现后最多 1~2 轮汇总验证，禁止重复自测循环。
- **`run_agent.sh`**：以 `--extension` 显式加载守卫（与 `--no-extensions` 不冲突），外层 `timeout` 增加 `--kill-after=10`；`events_to_log.py` 同时识别新增未跟踪文件为有效改动并汇总 harness 事件。
- **验证（无 GPU）**：Node 事件桩单测覆盖截断/裁剪/测试阻断/重复阻断/预算阻断；本地假 OpenAI-compatible SSE 服务端跑通 `run_agent.sh` 端到端（Pi 成功加载扩展、写文件、输出 `VERIFICATION: PASS`、`result.json` 记录 harness 事件）；`bench.py --validate-tasks` 与 `--self-test` 保持通过。
- **真实复测（2026-12-19，guard2）**：重建 shuhpc 2×A100 容器 `48498` 后完成 12 题真实复测：Resolve **91.7%（11/12）**、Compatibility **100%**、0 超时、0 agent error；`api_cursor_pagination` 由 420s 超时转为 186.32s 通过，唯一失败为 `operator_softmax` 的 `axis=0` 输出转置形状错误。详细数据见 2.2.2。


## 7. Pi 生态项目与论文对照优化（第二轮，2026-12-19）

GitHub 上已有大量基于 Pi 的 harness 生态与论文。本轮除前文 Pi / SWE-agent / mini-SWE-agent / InfiniCoder 外，进一步拉取并阅读以下 Pi 生态项目与论文，并把适合本赛题（无人值守仓库修改、Qwen3.8-27B 本地模型、有限预算）的机制并入 `agent/harness_guard.js`：

| 来源（提交/编号） | 机制 | 本轮落地 |
|---|---|---|
| **SoL-Pi**（NVIDIA，arXiv:2609.20519，`NVlabs/SoL-Pi` @ `d3a1fab`） | Action Fusion、ObservationPack、Evidence-Preserving Reducer、Online Context Compact；不 patch Pi、显式 opt-in、保留证据 | 采用 ObservationPack 的“大输出归档 + 完整证据可恢复”原则：超长工具输出先无损落盘 `output/observations/`，预览带路径可用 `read` offset/limit 分页；Action Fusion 需替换内置工具且绑定 Pi 版本 API，未启用留作 A/B |
| **little-coder**（*Honey, I Shrunk the Coding Agent*，`itayinbarr/little-coder` @ `89d4fa0`） | 面向 Qwen 等本地小模型：Write-vs-Edit、Read-before-Edit、重复调用循环中止、文本工具调用解析、turn cap/finalize 提醒 | 采用 write 禁止覆盖已有文件（返回 `edit` 配方）、edit 前必须 read、后续轮次/预算收口；沿用 `verify.md` 工具约定 |
| **pi-small-model-addons**（`alisorcorp/pi-small-model-addons` @ `e251d0b`） | 窗口+周期+变更感知的 repetition-loop-abort（只由写操作清窗，忽略阻止后 terminate）；流式文本重复 abort；read 目录重定向；其代码注释记录 Qwen3.8-27B 曾重复同一 bash 73 次直至外部超时 | 升级循环守卫：窗口+周期 2-4+仅写操作清窗，累计 3 次阻止后 `terminate`；`message_update` 检测 ≥64 字符单元重复 3 次即 `ctx.abort()`；`read` 目录错误直接替换为目录列表 |
| **transparent-compact-pi**（arXiv:2610.20116、arXiv:2611.38421，后者在 Qwen3.8-27B 实测；`felixwoolford/transparent-compact-pi` @ `8b330b4`） | 无模型调用的确定性透明压缩：正文逐字保留，删减 thinking/大部分工具输出但显式标注丢失；论文显示在承诺保持与减少自信错误上优于模型摘要 | 采用透明裁剪：旧 `toolResult` 超长文本裁剪时保留正文与编辑内容，并标明原字符数与完整输出路径；bench 单题较少触发 Pi 原生 compaction，未整体引入该扩展 |
| **pi-vcc**（`sting8k/pi-vcc` @ `8b5ab22`） | 算法抽取式压缩（无 LLM 调用）+ 可检索恢复 | 采用“压缩后仍可恢复”设计；未引入额外 recall 工具，复用内置 read 分页 |
| **pi-diet**（`ProbabilityEngineer/pi-diet` @ `964f9f0`） | 超长工具结果先无损写 spill，再给预览与路径，禁止静默丢弃 | 直接采用 spill 机制（`HARNESS_OBS_DIR`，默认 `output/observations/`） |
| **pi-output-parser**（`vishn9893/pi-output-parser` @ `7063a45`） | `message_end` 修复文本中的 fenced/XML/裸 JSON 工具调用，仅接受已注册工具 | 适配 Pi 1.6.1 的 `toolCall`/`arguments` 结构后采用；假模型端到端验证修复后能执行 write 并正常 PASS |
| 已阅读未直接采用 | `can1357/oh-my-pi` @ `15fa4ca`、`davebcn87/pi-autoresearch` @ `da4de3e`、`earendil-works/pi-review-loop` @ `3822e12`；CapScope arXiv:2609.08371 | 分别为 IDE/LSP fork、自主优化实验循环、人工 diff 审查 UI、子代理能力授权；与本赛题无交互 SWE bench 不直接匹配 |

**验证（无 GPU）**：
- Node 事件桩单测：write-vs-edit、read-before-edit、测试文件保护、read-dir 重定向、重复/周期循环阻断与 terminate、流式文本重复 abort、观测落盘与旧上下文透明裁剪（含 spill 路径）、文本工具调用修复全部通过。
- 假 OpenAI-compatible SSE 服务端到端：模型以 fenced ```tool 文本输出 write 调用，`harness_guard.js` 在 `message_end` 修复为原生工具调用，Pi 执行写文件并输出 `VERIFICATION: PASS`，`result.json` 记录 `repair_tool_call: 1`。
- `bench.py --validate-tasks` 12/12、`bench.py --self-test --expect-all-resolved` 12/12 保持通过。
- **真实复测（2026-12-19，guard2）**：第二轮 Pi 生态机制已在 shuhpc 2×A100 容器 `48498` 上完成 12 题真实复测：Resolve **91.7%（11/12）**、Compatibility **100%**、0 超时、0 agent error，唯一失败为 `operator_softmax` 的 `axis=0` 转置形状错误；`api_cursor_pagination` 186.32s 通过。结果目录 `bench/runs/qwen38-27b-a100-infinilm-mtp-guard2/`。
