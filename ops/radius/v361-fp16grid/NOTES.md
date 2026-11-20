# v361-fp16grid —— 第 155 炮（fp16 单批也走稠密臂）

## 1. 血统与唯一变量

血统 = `v360-lown`（第 153 炮 `v358-gmask`，真机 8/8 Pass，衍生均分 22.48）。

**唯一变量**：`RadiusGridScan` 加一个编译期模板参数 `FP16`，块载入那一段二选一：

| | fp32（基线，一字不动） | fp16（本发新增） |
|---|---|---|
| GM 视图 | `GlobalTensor<float>` | `GlobalTensor<half>` |
| 块搬入 | `DataCopy(raw, gx[..], nf8)`，`nf8 = ceil(valid·DD/8)·8` | `DataCopy(rawH, gxh[..], nfh)`，`nfh = ceil(valid·DD/16)·16`（32 B 粒度） |
| 解成 fp32 | 不需要（本来就是） | `Cast(raw, rawH, RoundMode::CAST_NONE, al·DD)` |
| 之后 | `Duplicate(VEC_FAR)` → `Gather` 拆平面 → `d2` → `CompareScalar` → `GatherMask` → 取出时自剔除 → `RadiusPut` | **逐字相同** |

路由上多一行：`if (FP16 && !a.seg && a.n >= 256)` 里先 `if (a.n >= GRID_NB) { if (RadiusGridScan<DD,true>(...)) return; }`，
失败（UB 超预算自闸）才落回 `RadiusVecGateScanHalf`。fp32 侧只是把调用点写成 `<DD, false>`。

## 2. 为什么这一发在算法上是对的（不是"试一下"）

1. **fp16→fp32 无损**：`Cast(CAST_NONE)` 与手写 `RadiusHalf2Float`（全 65536 输入与 numpy 逐位对拍过）给同一组 fp32 值。
2. **判据逐位同**：稠密臂的 `d2` 累加次序（`(x0−y0)² + (x1−y1)² [+ (x2−y2)²]`，`Adds`→`Mul`→`Add`）与
   `RadiusDist2<DD,true>` 完全一致 ⇒ 同一组点判 `d2 <= a.r2` 的结果**逐位相同** ⇒ 输出逐槽相同。
3. **等价性前提与 fp32 版共用**：`!a.seg` ⇒ 一条升序全长扫描；`probe` 是死开关；门是超集（这里不需要门，
   因为稠密臂对 64 点块是**精确**判定，不是近似门）；`ignSame`/`cnt` 早退/空槽 `(-1,-1)`/32 B 行归属全部原样。
4. **尾块安全**：`[valid, al)` 的残留通道由 `Duplicate(VEC_FAR)` 兜住（`1e30` 平方溢出成 `inf`），
   `GatherMask` 又按 `maskCount = nvu` 截断 —— 与官方 265 行 L152–L157 的**不对称形态**一致。

## 3. 预期（预登记）

c7 是当前最烂的一格（`t/tbest = 8.58×`，60.981 µs），它的臂 `RadiusVecGateScanHalf` 与 c1 同病：
**64 点块内逐点标量复核**（GM 重读 3 分量 + `RadiusPut` 4 次范围判断 + 2 次 int64 GM 写 ≈ 每点 40 cycle）。
稠密臂每元素 ≈ 0.156 cycle（第 153 炮校准）⇒ 只要命中率不是低到 0.4% 以下，稠密臂就该快一个量级。

| 读数 | 判决 | 下一步 |
|---|---|---|
| 8/8 Pass 且 c7 降 ≥2× | fp16 稠密臂成立 | 把 `n >= GRID_NB` 也降到 256（fp16 侧），再谈写端 |
| 8/8 Pass 但 c7 不动 | c7 不在 `n >= GRID_NB` 或 `FP16` 假 | 加探针读 `n₇`/`FP16`，别瞎改 |
| c7 变慢 ≤1.3× | `Cast` 的固定开销占主导 | 换 plane 路（3 次 `DataCopyPad` 直取半字） |
| c7 变慢 >1.3× | `Cast` + `Gather` 两次过平面 | 同上 |
| 任一格 WA | fp16 判据与 golden 不同（fp16 算术？） | 加门 + 复核（退回 `RadiusVecGateScanHalf` 的 1.02 上界形态） |
| 任一格 507035 / RE | `LocalTensor<half>`/`Cast` 在该形态上不可用 | 永久退回 fp16 门控臂 |

c3–c6 走 fp32 实体化，UB 布局与基线**逐字节相同**（`oRAWH` 长度 0）⇒ 必须留在
94.7 / 1569 / 1022 / 602 µs 附近；c1/c2/c8 同理必须不动。

## 4. 风险

- **UB**：fp16 侧新增 `NB*DD*2` B（DD=3 ⇒ 12288 B）。手算 DD=3 `ubEnd ≈ 104768 B`（无 fp16 时 92480 B），
  远低于静态闸 `188*1024` ⇒ 不会因为超预算而静默退回（退回也不影响正确性，只让本发变 no-op）。
- **`Cast` 长度**：`al*DD`（al 是 64 的倍数 ⇒ 长度是 64 的倍数，满足向量单元对齐）。
- **`DataCopy` 尾部**：`nfh` 向上补到 16 half = 32 B，落点仍在 GM 张量最后一个 32 B 块内（与 fp16 门控臂 L784–786 同口径）。
- **kernel 体积**：`RadiusGridScan` 现在有 4 个实体化（2 个 DD × 2 个 FP16），源码 92876 B → 本发 ~96 KB，远低于 390 KB。

## 5. 判决表（真机读数后回填）

（待第 155 炮）

## 6. 附注

- 本包 NOTS 只写自己那一炮的 sid（台账纪律）。
- 改完向量段必须另跑 `build/_syn342.py`（hostsim 不编译 `[CORE-BEGIN]` 之前的 `RADIUS_HAVE_VEC` 段）。
