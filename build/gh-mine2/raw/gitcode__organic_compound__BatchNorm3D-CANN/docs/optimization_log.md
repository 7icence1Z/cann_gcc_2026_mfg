# BatchNorm3D 优化记录（optimization_log.md）

> 原则：正确性冻结后才优化；每次优化独立验证（CPU UT 33/33 + 上板 33/33）；性能数据来自 msProf。

## 基线（详见 docs/perf_baseline.md）

- 算法：中心化两遍统计（3 读 1 写）+ 按 C 切核，无跨核通信
- vector 指令按 64 元素 masked 分块（每 tile 每逻辑 op 多次调用）
- 瓶颈：**scalar pipe 92.2% 忙**（fp32_real 175us）；MTE2 36%、vec 57% 有富余 → 不是访存受限

## O2：vector 指令 Level 0 批量 repeat（已采纳，2026-09-13）

**改了什么**：7 个分块 helper（VecDuplicate/VecAdds/VecMuls/VecMul/VecAdd/两个 Cast）
从"每 64 元素一次 masked Level 2 调用"改为"Level 0 无 mask 批量 repeatTime × 64 元素
+ 尾块单次 masked Level 2"。每个 tile 每逻辑 op 的指令发射次数从 ~128 降到 2，
直接削减 scalar pipe 的地址/边界/掩码计算压力。

**为什么低风险**：只改 helper 内部（公共语义不变：满段无 mask、尾段 masked ≤64 元素）；
CPU UT 33/33 全过（数值位级不变）、上板 33/33 全过、尾块/多核用例（fp16_tail_unaligned、
fp32_multitile）无回归。

**踩坑记录（详见 docs/debug_log.md D12/D13）**：
1. Duplicate 的 Level 0 签名是裸 stride 参数（uint16 blkStride, uint8 repStride=8），
   不是 UnaryRepeatParams 结构；
2. vcvt（Cast）单 repeat 固定 64 个 dst 元素：f16→f32 用 {1,1,8,4}（src 128B=4 块）、
   f32→f16 用 {1,1,4,8}（dst 128B=4 块、src 256B=8 块）。stride 给错会在 CPU 模拟的
   越界检查下 SIGABRT 或读越界出 NaN——两种症状都在本轮出现过。

**效果**（msprof 3 次采集，profiles/msprof_o2_pipeutil/）：

```text
fp32_real（1M 元素）: 175.22 -> 130.60 us（-25.5%）
fp16_mid_random:       21.08 -> 16.94 us（-19.6%）
fp32_large_mean_small_var: 11.96 -> 9.02 us（-24.6%）
11 用例 kernel 总耗时: 288.5 -> 234.0 us（-18.9%）
（≤25us 的小用例以 ~6us 固定启动开销为主，变化在噪声内）
```

pipe 变化（fp32_real）：vec 忙时 96.1→30.6us（-68%，掩码/发射开销消除）、
scalar 忙时 154.9→113.9us（-26.5%，kernel 提速几乎全部来自 scalar 减压）；
scalar 占比 92.2%→91.8% 不变——**瓶颈仍是 scalar pipe**，残余 ~114us 来自
DataCopyPad 建参、tile 循环索引、ReduceSum V→S 同步（O2 未触及）。

## 未采纳的优化候选（记录备查）

1. **sum+sumsq 单遍统计**（3 读→2 读 GM）：MTE2 管线仅 36% 忙，多读不是瓶颈；
   且引入大均值下的灾难性抵消风险（需要专门用例验证）。当前不采纳。
2. **ReduceSum Level 0 大块归约**：每通道 3×(ubFactor/64) 次 V→S 同步仍是 scalar 压力
   来源之一；Level 0 mask 语义复杂（mask 位对应 block），风险收益比不佳，暂缓。
3. **S 维跨核切分**（C < 核数时并行度不足）：需要 workspace + 跨核归约 + SyncAll，
   复杂度高；baseline 已覆盖题面典型场景（C=512 ≥ 40 核）。不采纳。
4. **异步双缓冲流水**（TQue 深度 2 已就绪，但加载-计算串行）：改造为下一 tile
   提前 DataCopy 需重构三 pass 循环结构，中等风险，暂缓。
5. **n 分组合并搬运**（小 DHW 时一次搬多个 n 平面）：DataCopyPad 的 blockCount 参数
   天然支持；DHW 很小的 shape 才受益，暂缓。
