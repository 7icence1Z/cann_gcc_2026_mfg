# v1751-seggate-ctz —— `RadiusGridScan` `segGate` 热路径用 `__builtin_ctz` 替代逐段 `GatherMask + PIPE_ALL`

**状态：`sid：未发`。本地门禁待下方验证，所有性能预期标 `[UNVERIFIED]`。**

## 1. 血统

- 父包：`ops/radius/v940-c2vec`（整目录复制）
- 未改动文件：`op_host/radius.cpp`、`op_kernel/radius_tiling.h`、`op_kernel/tiling_key_radius.h` 与 `v940-c2vec` 逐字节相同。
- 唯一改动文件：`op_kernel/radius.cpp` L1315–1350（净删代码，0 新增 UB，0 新增向量指令）。

## 2. 唯一变量

`RadiusGridScan<DD, FP16>` 中 `segGate = ((qs1 - qs0) * a.k > 4096)` 为真时的热路径（在判题机上直接命中 **c6**，c6 每核 `1082 × 16 = 17,312 > 4096`，且 `NB = 512 ⇒ nseg = 16`）：
- 原版 L1322–1347：已逐段标量读取 `uint32_t m = mkw.GetValue(s)`，但在 `m != 0` 时又为这 32 bit 调用 1 次 73-cycle `GatherMask` + 1 道 `PipeBarrier<PIPE_ALL>()` + 标量读 `sel.GetValue(r)` + `/(DD*4)` 除法。
- 本包：拿到非零 `uint32_t m` 后直接用 `while (m != 0u && cntq < kk) { idx = (s << 5) + __builtin_ctz(m); m &= (m - 1u); ... }` 提出命中下标（`CompareScalar` LSB-first 位序与 `__builtin_ctz` 已由 `v653-bitscan` 和 `v1730-q32p64-cells` 8/8 Pass 双重真机证实）。

## 3. `[UNVERIFIED]` 预期收益与预登记判据

- 预期收益 `[UNVERIFIED]`：c6 每个 512-点块里 8–16 个非零段各省 1 次 73-cycle `GatherMask` + `PIPE_ALL`（预计每查询省 300–500+ cycle ⇒ **c6 `385.8 → ~150–250 µs`，1.5×–2.5× 提速**，单格 `+3~+8` 分，均分 `+0.4 ~ +1.0`）；且代码体积不增反减，不反噬 µs 四格。
- 预登记判据：8/8 Pass 且 c6 `< 320 µs` 为兑现；c6 `>= 380 µs` 为未兑现（说明 c6 并非停在 `segGate` 的 `GatherMask` 上）。
