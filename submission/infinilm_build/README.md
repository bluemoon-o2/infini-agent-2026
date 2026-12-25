# InfiniLM 0.17.0 自编译部署记录（A100-PCIE-40GB ×2）

本题要求使用 InfiniLM 推理引擎与指定模型 Qwen3.8-27B（`Qwen/Qwen3.8-27B`，架构 `Qwen3_5ForConditionalGeneration`，bf16 权重约 55.6GB）。本目录记录实际跑通推理服务与 12 题 Agent 评测的构建/启动配方。

## 1. 组件与版本

- InfiniLM：`InfiniTensor/InfiniLM`（版本 0.17.0；源码副本构建）
- InfiniCore（InfiniRT / InfiniCCL）：`third_party/InfiniCore`
- InfiniOps：`third_party/InfiniCore/submodules/InfiniOps`
- CUDA 12.6，`CMAKE_CUDA_ARCHITECTURES=80`，`CXX11 ABI=0`
- Python：3.12（torch-free 推理配置，不需要在 InfiniLM 中加载 torch）

## 2. 构建步骤

### 2.1 InfiniRT / InfiniCCL

按 InfiniLM 官方 `build-nvidia-inference.md` 配置（`INFINI_ROOT=<prefix>`，`WITH_NVIDIA=ON`，`CXX11 ABI=0`，`WITH_TORCH=OFF`），安装到 `<prefix>`，产出 `libinfinirt.so`、`libinfiniccl.so`、`libtvm_ffi.so` 与头文件。

InfiniCCL 需要链接新版 NCCL：运行时 `LD_LIBRARY_PATH` 必须把 `<prefix>/lib` 与
`/opt/conda/envs/tp/lib/python3.12/site-packages/nvidia/nccl/lib` 放在系统旧版 NCCL 之前，
否则 `transformers -> torch` 会报 `undefined symbol: ncclCommWindowRegister`；
也不能把 `/usr/local/cuda/lib64` 放在前面，否则报 `__nvJitLinkCreate_12_8`。

### 2.2 InfiniOps（本地补丁）

构建时使用 `cmake` 参数：

```
-DWITH_CPU=ON -DWITH_NVIDIA=ON -DWITH_TORCH=OFF -DWITH_LINKED=ON \
-DAUTO_DETECT_DEVICES=OFF -DAUTO_DETECT_BACKENDS=OFF \
-DGENERATE_OPERATOR_CALL_INSTANTIATIONS=ON -DGENERATE_PYTHON_BINDINGS=OFF \
-DBUILD_NVIDIA_FLASH_INFERENCE=ON -DBUILD_NVIDIA_W4_MARLIN=OFF \
-DINFINI_OPS_OPS=<path>/infinilm_build/my_qwen38_ops.json \
-DCMAKE_CUDA_ARCHITECTURES=80 \
-DCMAKE_CXX_FLAGS=-D_GLIBCXX_USE_CXX11_ABI=0 \
-DCMAKE_CUDA_FLAGS=-D_GLIBCXX_USE_CXX11_ABI=0
```

本地补丁仅用于缩短编译时间并补全 Qwen3.8 所需算子：

1. `cmake/NativeFlashAttention.cmake`：只编译 `bf16` + `head_dim=256` 的 4 个 flash kernel（Qwen3.8 full attention 需要 `hdim=256` bf16）。
2. `src/native/cuda/nvidia/ops/flash_common.cc`：只声明/分派 256 bf16 的 `launch*` 符号，去掉 fp16 与其他 head_dim 分支，避免链接不存在符号。
3. `scripts/configs/my_qwen38_ops.json`：在原始 `infiniops_ops_nvidia_dense_sampling_torch_free_no_marlin.json` 基础上，把
   `div`、`tanh`、`scaled_dot_product_attention`、`fused_qk_norm`、`fused_qk_rms_norm`
   标记为 `{"public_api_only": true}`，使 InfiniLM 全量模型源码可编译。

### 2.3 InfiniLM 源码与 Qwen3.8 MTP 补丁

在 InfiniLM 0.17.0 源码根目录应用 `qwen38_mtp.patch`（`install.sh` 在检测到源码尚未含 `--use-mtp` 时会自动应用）：

```
patch -p1 < infinilm_build/qwen38_mtp.patch
```

补丁内容（共 23 个文件，完整列表见 `qwen38_mtp.patch` 头部 `---/+++`）：

- **内置 MTP head 绑定**：`Qwen35ForCausalLM` 绑定 `mtp` child（`Qwen35MtpHead`，`pre_fc_norm_embedding` / `pre_fc_norm_hidden` / `fc` / `layers.0` / `norm`），共享 `embed_tokens` 与 `lm_head_`；`_remap_qwen3_5` 保留 `mtp.*` 权重，`_is_qwen_offset_norm` 对 MTP norms 应用 `+1` 层偏移。
- **独立第 65 个 KV cache**：MTP full-attention 层需要自己的 KV；`Qwen35Model::append_mtp_cache` 在 64 层 target KV 后追加第 65 层 MTP KV（`forward_context.kv_cache_vec` / `conv_state_vec` / `ssm_state_vec` 占位），MTP 前向使用 `Input::mtp_mode` 触发 `Qwen35MtpHead`，与 target 64 层完全分离。
- **流水线化投机解码**（`speculative_runner.py`）：prefill 仅做一次 target forward 得到首 token `t0`，随后 MTP first pass 写 MTP KV 并缓存下一轮首 draft；decode 不再每步跑额外 base forward，scheduler 只提供未处理的上一个 emitted token `y`，verify 输入 `[y, first_draft, ...]` 长度 K 一次完成 target 校验、部分前缀接受与 next draft 生成；verify 后 refresh MTP KV 产出下一轮首 draft。
- **部分前缀接受 + per-token 状态快照**：`_SpeculativeCacheReservation` 为每个 request 预分配 K 行 mamba pool，`MambaMetadata.snapshot_state_indices` shape `[K, R]`；C++ `Qwen3NextCausalConv1D::forward` 与 `Qwen3NextGatedDeltaNet::forward` 在 snapshot 模式按 token 循环，使用 strided view 调 `CausalConv1d` / `RecurrentGatedDeltaRule` 将每步 conv/GDN 状态写入独立 scratch row；commit 按最长可接受前缀 L 采用 `snapshot_rows[L-1]` 并释放原行/其余行，随后 target KV 只保留已接受前缀对应的块。相比 all-or-nothing 接受（平均 ~1.88 tokens/call），部分接受提升到平均 ~3.7 tokens/call。
- **MTP 递归 draft hidden 模式**：`INFINILM_MTP_HIDDEN_MODE=mtp|vllm|target`（默认 `mtp`，用上一 MTP hidden 继续递归，实测 draft 接受率最高）；`INFINILM_MTP_TRACE=1` 可打印每步 accept pattern 与 `draft/verify/refresh/total` 耗时；默认每 25 步打印 `MTP stats calls/requests/accept_rate/emitted_per_request`。
- **兼容与正确性**：decode 批次缺少 pending state 时回退 plain target decode；`cache_manager.append_slots` 支持已分配 provisional extra blocks 的流水线 decode；verify/commit 允许 `req.get_total_length() in (base_len, base_len+1)`。greedy 语义由 target verify argmax 决定（数学上 lossless）；bf16 下 verify 的 K-token packed kernel 与单 token decode kernel 存在数值差异，长文本 greedy 在接近 tie 的位置可能翻转（短输出/评测质量无下降，见 `TECH_REPORT.md` 回归记录）。

在 InfiniLM 源码目录使用 xmake（或 `pip install -e ".[server]" --no-build-isolation`）：

```
export INFINI_ROOT=<prefix>
export INFINILM_CXX11_ABI=0
export PYBIND11_INCLUDE=/opt/conda/envs/tp/lib/python3.12/site-packages/pybind11/include
export PYTHON_INCLUDE_DIR=/opt/conda/envs/tp/include/python3.12
xmake f -y -m release --cxx11-abi=0 --capability-profile=release
pip install -e ".[server]" --no-build-isolation
```

### 2.4 模型模板与启动参数

- 为避免默认进入 thinking 导致大量 token 消耗，将模型目录 `chat_template.jinja` 首行加入默认关闭 thinking 的 Jinja set（保留原始备份；可通过请求参数 `enable_thinking` 覆盖）：
  `{%- set enable_thinking = enable_thinking if enable_thinking is defined else false %}`
- 启动命令（`start_model.sh` 已封装）：

```
INFINILM_MODEL_PATH=/path/to/Qwen3.8-27B INFINILM_TP=2 \
INFINILM_DTYPE=bfloat16 INFINILM_MAX_NEW_TOKENS=16384 \
INFINILM_MAX_CACHE_LEN=32768 INFINILM_MAX_BATCH_SIZE=4 \
INFINILM_NUM_BLOCKS=128 INFINILM_BLOCK_SIZE=256 \
INFINILM_ATTN_BACKEND=flash-attn \
./start_model.sh
```

MTP 相关启动参数（`start_model.sh` 已封装；注意：2026-12-19 多轮 tool-call 复测中 MTP 服务端偶发解码卡死，`start_model.sh` 现默认 `INFINILM_USE_MTP=0` 关闭，需显式 `INFINILM_USE_MTP=1` 开启）：

```
--use-mtp --num-draft-tokens 4
# 环境变量：INFINILM_MTP_HIDDEN_MODE=mtp（默认）
```

关键约束（实测）：

- `--disable-prefix-caching` 必须开启：Qwen3.5/Qwen3.8 使用 Mamba/GDN recurrent cache，InfiniLM 会拒绝启动并提示 `Prefix caching is not supported for Mamba-cache model 'qwen3_5' yet`。
- `--enable-graph` 对 recurrent 模型会被跳过（`paged graph prepare cannot restore this model's state`），不产生加速。
- `--num-blocks 256` 会因显存不足在 `allocateParameterMemory` OOM；128 可稳定运行（每卡约 32GB）。
- 不支持 `--pre-transpose`（权重转置拷贝触发 InfiniRT size-class allocate 失败）。

## 3. 实测速度（2×A100-PCIE-40GB，bf16，TP=2）

| 配置 | 测试 | 结果 |
|---|---|---|
| 无 MTP（旧） | 单流 decode，`temperature=0`，512 tokens | 约 32.2–32.7 tok/s |
| 无 MTP（旧） | 4 并发各 128 tokens（连续批处理） | 512 tokens / 4.50s = **113.8 tok/s** 合计 |
| **MTP（`--num-draft-tokens 4`, hidden=`mtp`）** | 单流，512 tokens（含 prefill + HTTP） | 8.565s = **59.8 tok/s** |
| **MTP** | 单流，128 tokens（含 prefill + HTTP） | 2.593s = **49.4 tok/s**（decode-only ~56 tok/s） |
| **MTP** | 单流，256 tokens（含 prefill + HTTP） | 4.39–4.63s = **55–58 tok/s** |
| **MTP** | 4 并发各 128 / 256 tokens（连续批处理） | 512/4.56s = **112.4 tok/s**；1024/8.85s = **115.7 tok/s**（与旧 113.8 基本持平） |
| **MTP** | 服务端统计（完整 bench 结束：10875 calls） | accept_rate ≈ **90.7%**, emitted ≈ **3.70 tokens/call**（旧 all-or-nothing ~1.88） |
| **MTP** | MTP 子阶段耗时（单流） | draft ≈ 6 ms, verify ≈ 36–38 ms, refresh ≈ 3 ms, total ≈ 46 ms/call |

- 单流 decode 达到 **≥50 tok/s** 目标（512 tokens 端到端 59.8 tok/s；decode 稳态约 60 tok/s）。
- 瓶颈：bf16 权重 55.6GB 每步需完整读取，单流受 HBM 带宽物理约束（双卡理论约 56 tok/s 上限）；MTP 通过每步多接受约 2.7 个 draft tokens 摊薄权重读取，使有效单流速度超过朴素权重带宽上限。InfiniLM 对 Qwen3.5 未启用 CUDA graph，跨 NUMA 双卡 NCCL allreduce 是主要剩余开销；`--disable-prefix-caching` 使 Agent 每轮需重新 prefill 上下文（~1160 tok/s）。
- 稳定配置：`--num-blocks 128`（256 OOM）；`--block-size 256`；`--max-batch-size 4`；`--num-draft-tokens 4` 时 mamba pool（32 行，行 0 保留）可支持 batch 4 × (4 原始 + 16 快照) = 20 行；不宜在 batch 4 下继续增大 K。
