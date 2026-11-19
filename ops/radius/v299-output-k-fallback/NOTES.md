# v299-output-k-fallback

底座为 TP1 已通过的 [v273-v202-lineowner](../v273-v202-lineowner/NOTES.md)。唯一上传源码差异在 `op_host/radius.cpp`，用于多批输入恢复取不到的 `max_num_neighbors`。空 InferShape 保留，让调用方提供输出描述。

- 单批输入，以及任何显式提供 K 的输入，都沿用 v273 的处理。新分支仅在 `Bx>1 || By>1` 且缺失 K 时开启。
- 此时如已知为紧凑 ND `[2,E]`，且 `M>0`、`E<=4000000`、`E % M == 0`，使用 `K=E/M`。已知的两行宽度与 M 不相容时返回 tiling 失败。
- 输出描述缺失、未定或形状不是两行矩阵时走原来的默认值 32。显式 K 优先，因此本包也保留 v273 在属性与输出描述不一致时的行为。
- 完整 kernel、tiling 结构、dtype key 均与 v273 逐字节相同。零 workspace，提交面四文件 LF。

## 本地结果

```text
python -B refs/radius-research/verify_v299_output_k.py
python -B tools/pre_submit.py ops/radius/v299-output-k-fallback --base ops/radius/v273-v202-lineowner --cell closed-attr-global-scan
```

真实 Host 回调和 kernel 入口在 SDK stub 下运行。常规属性的 488 次执行与 v273 逐元素相同。多批缺失 K 的 `[2,12]` 与 `[2,0]` 各跑四种块数，8 次参考对拍全部一致。单批缺失 K 的 FP32/FP16 各跑四种块数，8 次输出与 v273 和参考逐元素相同。单批输出声明为非默认宽度或非整除宽度的两组控制中，tiling 字段和原版相同。另覆盖多批显式 K 优先、未知形状回退、非整除和过大输出宽度拒绝。门禁 PASS，S6 指定格零差。旧 S4 对字面参考有 64/519 分歧，门禁按 S6 联判，Host 变更由完整入口复现验证。

| 上传文件 | MD5 |
| --- | --- |
| `op_host/radius.cpp` | `6d0c77989d66cd366bbd121c015bb00f` |
| `op_kernel/radius.cpp` | `ec53d7bb4573d7627661d0b9b7bbb389` |
| `op_kernel/radius_tiling.h` | `500da3238c8f7e409d1be9a6f48967da` |
| `op_kernel/tiling_key_radius.h` | `617ecda0a215f355f7493123eb2fefc3` |

## 预登记

历史 [TP1 批数探针](../v215-bxby/NOTES.md) 支持单批，单批控制覆盖缺失 K 时的原路径。TP1 Pass 后以 TP2 是否 Pass 判定这次提交结果。TP2 若 WA，仅记录当次读数。平台是否触发 K 回退、TP2 是否存在这一故障，都无法从 WA 小数反推出。TP1 若失败，先核对平台终态及新增 Host 路径。

## §5 判题留档

2026-11-19 16:56:36（北京时间），SID `6afeb9c485ad43bbe0fd9203`。

| 用例 | 状态 | Precision | 耗时 |
| --- | --- | --- | --- |
| TP1 | Pass | `1` | 65.111 µs |
| TP2 | WA | `0.18125000000000002` | 11.000 µs |
| TP3–TP8 | Skipped | | |

平台归档的四份源码与上表 MD5 对应的本地文件逐字节一致。本次 TP1 保住了通过状态，TP2 与 v273 的显示读数相同。此次返回未暴露 K 是否由输出形状恢复。
