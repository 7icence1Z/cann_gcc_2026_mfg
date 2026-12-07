# BatchNorm3D 性能基线记录（perf_baseline.md）

> 采集时间：2026-09-13。硬件：Ascend 910B3（40 AIV 核，AIV 主频 800MHz，UB 192KB）。
> 工具：msProf（CANN 8.5.2，--aic-metrics=PipeUtilization / Memory）。
> 原始数据：`profiles/msprof_memory_baseline/`、`profiles/msprof_pipeutil_baseline/`、
> O2 后：`profiles/msprof_o2_pipeutil/`（3 次采集，per_case_compare.csv 为对比表）。

## 1. 基线版本说明

- 算法：中心化两遍统计 + 归一化（3 读 1 写 GM）+ 按 C 切核（无 workspace/跨核通信）
- vector 指令按 64 元素 masked 分块调用（ELEMS_PER_REPEAT=64）
- 所有 GM 搬运 DataCopyPad；fp16 走 fp32 计算域

## 1b. O2 优化后（当前版本）关键数据

```text
fp32_real: 175.22 -> 130.60 us（-25.5%）；11 用例 kernel 总量 288.5 -> 234.0 us（-18.9%）
fp32_real pipe：scalar 92.2%→91.8%（154.9→113.9us）、vec 57.2%→24.7%（96.1→30.6us）、
               mte2 35.8%→47.3%（60.2→58.6us）、mte3 12.0%→16.3%
瓶颈结论更新：scalar 仍为第一约束（残余 ~114us：DataCopyPad 建参/tile 循环/ReduceSum 同步），
              MTE2 成为第二约束；vec 已接近空闲。理论上限 ~59us（MTE2 地板），还有 ~2.2x 空间。
详见 docs/optimization_log.md O2 节。
```

## 2. 上板 kernel 耗时（msprof op_statistic）

| 用例 | dtype | 元素数 | BlockDim | kernel 耗时(us) | scalar% | vec% | mte2% | mte3% |
|---|---|---|---|---|---|---|---|---|
| fp32_small_allones | fp32 | 32 | 4 | 11.84 | 56.4 | 6.3 | 17.0 | 7.7 |
| fp32_mid_random | fp32 | 32768 | 32 | 25.22 | 63.2 | 23.3 | 12.1 | 4.9 |
| **fp32_real** | fp32 | 1048576 | 40 | **175.22** | **92.2** | 57.2 | 35.8 | 12.0 |
| fp16_mid_random | fp16 | 32768 | 32 | 21.08 | 62.3 | 37.1 | 9.3 | 5.9 |
| fp32_c_nondiv | fp32 | 2400 | 10 | 10.02 | 87.6 | 16.6 | 34.8 | 23.4 |
| fp16_tail_unaligned | fp16 | 90 | 3 | 7.14 | 92.3 | 20.8 | 20.6 | 13.5 |
| fp32_zero_var_ch | fp32 | 216 | 4 | 6.66 | 89.9 | 16.7 | 24.2 | 16.4 |
| fp32_large_mean_small_var | fp32 | 4096 | 4 | 11.96 | 79.8 | 44.5 | 14.0 | 8.5 |
| fp16_tiny_eps | fp16 | 256 | 4 | 7.26 | 89.9 | 17.8 | 22.5 | 15.3 |
| fp16_small_allones | fp16 | 32 | 4 | 5.98 | 87.8 | 15.1 | 15.4 | 12.3 |
| fp32_multitile | fp32 | 128 | 1 | 6.12 | 93.0 | 15.4 | 17.9 | 8.2 |

小 shape 有约 6us 固定启动开销；fp32_real（1M 元素）各核负载 92.2% scalar 忙。

## 3. 带宽与瓶颈分析（fp32_real）

- GM 流量：3 读 × 4MiB + 1 写 × 4MiB = 16MiB → 有效带宽 96.6 GB/s
- MTE2/MTE3 实际活跃吞吐 ~209 GB/s，即搬运管线仅 36% 忙
- **瓶颈：scalar pipe（92.2% 忙）**——64 元素分块导致每 tile 每逻辑 op 4 次调用、
  12288 个 tile 的 int64 索引运算、4096 次 ReduceSum V→S 同步
- vector 57%、MTE2 36%、MTE3 12%：访存与计算管线都有余量，不是访存受限
- 若带宽受限（500GB/s）理论下限 ~34us，当前 175us → 5x 优化空间，全部来自 scalar 减压

## 4. 端到端开销观察（宿主侧占绝对主导）

单进程 11 用例总耗时 ~4.5s，其中 11 个 kernel 合计仅 285us（0.006%）：
- aclrtResetDevice 单次 ~2.0s、首次 GetWorkspaceSize ~1.25s（算子库加载）
- AI Core 利用率 1.74%——端到端完全宿主侧受限，与 kernel 无关

## 5. 其他结论

- 负载均衡好：fp32_real 的 512 通道分 40 核（13+5），最慢核 170.6us vs 均衡 168.0us，仅 1.5% 损失
- fp16 净收益：同 shape fp16 比 fp32 快 16%（MTE2 减 34% > vector 增 36%）
- UB 用量 ~6.5KB/192KB，无压力
- msprof 的 Memory 指标列不可信（带宽数值 ~1000x 偏差），带宽结论来自管线忙时推算
