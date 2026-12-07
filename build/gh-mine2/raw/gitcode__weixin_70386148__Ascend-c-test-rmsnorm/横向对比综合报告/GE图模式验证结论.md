# GE 图模式验证结论

> 验证日期：2026-10-21 ～ 2026-10-22
> 设备：Ascend950PR_9589（物理卡1，`ASCEND_RT_VISIBLE_DEVICES=1`，验证期间空闲）
> CANN：9.2.0（`/usr/local/Ascend/cann-9.2.0/set_env.sh`）
> 结论范围限定：**当前仓库实现、当前接入方式和已测环境**。仅推理、固定 shape、y 输出；
> 验证脚本的 eager/aclgraph 等其它模式不在本轮范围，aclgraph 支持性不从本结果推断。

## 1. 验证方法

统一使用 `integration-demos/ge-smoke/verify_ge.py`：对每个入口独立执行三阶段——
① 纯 ATen RMSNorm 残差块过 TorchAir GE fullgraph（环境基线，不可跨环境替代）；
② 原算子 eager 数值对拍；③ 原算子 GE fullgraph 数值对拍。
`fullgraph=True`、关闭 Dynamo 错误回退、记录 backend 调用与 FX/GE dump，
防止把 eager、`backend="eager"` 或静默回退误判为 GE 通过。

## 2. 各环境版本

| 环境（入口） | torch | torch_npu | TorchAir |
|---|---|---|---|
| sunyy_triton（builtin / triton） | 2.7.1+cu126 | 2.7.1.post8 | torch_npu 内置 |
| sunyy_cannbot（cannbot） | 2.12.0+cpu | 2.12.0 | torch_npu 内置 |
| sunyy_catlass_dsl（catlass-dsl） | 2.9.0+cpu | 2.9.0.post6 | torch_npu 内置 |
| sunyy_pypto（pypto-tensor / pro） | 2.12.0+cpu | 2.12.0 | torch_npu 内置 |

## 3. 逐实现结果表

主测 shape (16,4096) bf16；builtin 补测 (1,22528) bf16 与 (4,16,4096) fp16。

| 实现 | shape/dtype | ATen基线 | eager | 目标backend_calls | 最深到达阶段 | 结论 | 关键原因 | 证据（相对本仓） |
|---|---|---|---|---|---|---|---|---|
| builtin（torch_npu.npu_rms_norm，参照系） | 16×4096 bf16 | PASS | PASS | 1 | complete | **PASS** | GE 图保留 `RmsNorm` 单算子节点，无数学分解 | `integration-demos/ge-smoke/results/20261021_232825/builtin_16x4096_bf16/` |
| builtin | 1×22528 bf16 | PASS | PASS | 1 | complete | **PASS** | 同上（两次重复运行均 PASS） | `.../builtin_1x22528_bf16_a/`、`..._b/` |
| builtin | 4×16×4096 fp16 | PASS | PASS | 1 | complete | **PASS** | max_abs=9.8e-4（fp16 容差内） | `.../builtin_4x16x4096_fp16/` |
| Triton-Ascend | 16×4096 bf16 | PASS | PASS | 0 | target_ge：Dynamo 追踪 | **不可达** | Dynamo 无法追踪 triton JIT 运行时（`NPUDriver.get_current_device` 被官方标记 skip） | `.../triton_16x4096_bf16/` |
| CANNBot-DSL | 16×4096 bf16 | PASS | PASS | 0 | target_ge：Dynamo 追踪 | **不可达** | `SourcelessBuilder` 无法包裹自定义类 `cannbotdsl.dtypes.DType`（追踪期构造 `RmsNormDSL(dtype=…)`） | `.../cannbot_16x4096_bf16/` |
| CATLASS DSL | 16×4096 bf16 | PASS | PASS | 0 | target_ge：Dynamo 追踪 | **不可达** | 追踪期 `from_dlpack` 真实执行失败（`DlpackBridgeError`，其 `str()` 为 C 实现，FakeTensor 无法走 dlpack 桥） | `.../catlass-dsl_16x4096_bf16/` |
| PyPTO Tensor | 16×4096 bf16 | PASS | PASS | 0 | target_ge：Dynamo 追踪 | **不可达** | `SourcelessBuilder` 无法包裹 `pypto.pypto_impl.TileOpFormat`（追踪期构造 `pypto.Tensor`） | `.../pypto-tensor_16x4096_bf16/` |
| PyPTO Pro | 16×4096 bf16 | PASS | PASS | 0 | target_ge：Dynamo 追踪 | **不可达** | pybind11 C 扩展函数不可追踪（`_ES_NAME[str(dt)]` 中 `str(dt)` 为 C 实现） | `.../pypto-pro_16x4096_bf16/` |
| Ascend C Basic | — | — | — | — | — | **未验证** | 原始性能实现为 CLI，无保持原 kernel 的框架/GE 接入，接入条件未具备 | — |
| Ascend C Tensor API | — | — | — | — | — | **未验证** | 同上 | — |
| CATLASS C++ | — | — | — | — | — | **未验证（接入条件未具备）** | torch 扩展已有 `TORCH_LIBRARY(catlass)` + `PrivateUse1` 注册（`integration-demos/catlass-torch-ext/catlass_op/src/catlass_torch.cpp:81-88`），但**无 Meta/Fake 注册、无 TorchAir GE converter** | 源码审阅 |

所有入口的环境基线（ATen GE）均各自独立通过；失败均发生在 target_ge 阶段的 Dynamo 追踪期，
**没有任何一个自定义实现进入过 GE backend**（backend_calls=0），因此不存在"GE 转换/编译/执行期"的失败样本。
仓内 path-c 的高层替代 kernel（AscendC::RmsNorm 算子包）成绩未计入 Basic/Tensor API。

## 4. 七语言评分表用 GE 结论（简短版）

| 语言 | GE fullgraph 结论（当前接入方式） |
|---|---|
| Triton-Ascend | 不可达：JIT 运行时追踪断裂 |
| Ascend C Basic | 未验证：无框架/GE 接入（CLI 实现） |
| Ascend C Tensor API | 未验证：同上 |
| CANNBot-DSL | 不可达：自定义 DType 类追踪断裂 |
| CATLASS C++ | 未验证：缺 Meta/Fake 与 GE converter |
| CATLASS DSL | 不可达：from_dlpack 追踪期失败 |
| PyPTO（Tensor/Pro 同家族，均测） | 不可达：框架对象构造与 pybind11 扩展追踪断裂 |

参照系：`torch_npu.npu_rms_norm` 三 shape 全 PASS，证明本机 TorchAir→GE 链路健康，
上述"不可达"均为语言接入层原因，非环境或 GE 本身问题。

## 5. 环境与脚本修改记录（本轮所有变更）

环境修复（缺失依赖补装，未升级既有包）：

| 环境 | 补装 | 原因 |
|---|---|---|
| sunyy_triton / sunyy_cannbot / sunyy_catlass_dsl / sunyy_pypto | protobuf 4.25.3 | torchair `ge_ir_pb2` 导入必需，原缺失导致 `ENVIRONMENT_FAIL` |
| sunyy_cannbot / sunyy_catlass_dsl | decorator 5.3.1 | GE TeFusion Python 适配器必需 |
| sunyy_cannbot / sunyy_catlass_dsl | scipy 1.18.1、attrs 26.1.0、psutil 7.2.2 | 同上（基线 GE 初始化失败的三次证据保留于 `cannbot_envfail_*`） |

脚本兼容修复：`verify_ge.py` 中 `config.debug.fx_summary.type = None` 在本版 TorchAir
仅接受 `'csv'`，已改为 try/except 兜底（原意图在新版本仍生效）。其余逻辑未改动。

## 6. 可复现命令

```bash
cd /data/s50064388/PyPTO-rmsnorm/upload-repo
source /usr/local/Ascend/cann-9.2.0/set_env.sh
export ASCEND_RT_VISIBLE_DEVICES=1   # 空闲健康卡

# builtin（参照系）
timeout --signal=TERM --kill-after=30s 300s \
  /root/miniconda3/envs/sunyy_triton/bin/python integration-demos/ge-smoke/verify_ge.py \
  --impl builtin --output <新目录>
# triton 同上，--impl triton，timeout 600s
# cannbot：/root/miniconda3/envs/sunyy_cannbot/bin/python，timeout 600s
# catlass-dsl：sunyy_catlass_dsl + CATLASS_DSL_PREBUILT_ASCENDNPU_IR=/data/s50064388/catlass/python/tla_dsl/3rdparty/AscendNPU-IR
# pypto-tensor / pypto-pro：sunyy_pypto + TILE_FWK_DEVICE_ID=1，timeout 900s
# 补测 shape：--shape 1 22528 / --shape 4 16 4096 --dtype fp16
```

完整命令模板见 `integration-demos/ge-smoke/README.md`。

## 7. 验证边界与后续接入建议

**边界**：仅推理、固定 shape、y 输出、两组输入与原地更新缓冲对拍；主测 (16,4096) bf16，
builtin 另测两个补充 shape。builtin 的多 shape 通过不等于全 shape/dtype 支持的认证；
各失败入口的结论是"当前仓库实现 + 当前接入方式 + 已测环境"下的不可达，
**不构成对该语言 GE 能力的永久判定**。

**共性根因与接入建议**：四个失败入口的断裂点高度一致——被追踪函数体内发生了
Python JIT 启动、框架对象构造或 C/C++ 扩展调用。可行的最小接入路径（不改变本轮结论）：
1. 将 kernel 构造移出被追踪函数（预构建/缓存）；
2. 以 `torch.library` custom op 注册入口并补 **Meta/Fake** 实现（CATLASS C++ 已完成
   `TORCH_LIBRARY` 注册，只差 Meta/Fake 与 GE converter，是七个语言中接入条件最接近的）；
3. 为注册算子提供 TorchAir **GE converter**（`allow_in_graph` 不能替代 converter）。
