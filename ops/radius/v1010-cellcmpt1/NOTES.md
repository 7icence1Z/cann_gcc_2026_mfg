# v1010-cellcmpt1 —— 候选压实 3 次 `GatherMask` → 1 次 + DD 次 count 长 `Gather`

## 血统

- 父包：`ops/radius/v940-c2vec`（内核 md5 `3FDCDA816CE866E4E122719D2524F237`，134 063 B，判题基线 c4 = 584.988 µs）
- 本包：内核 md5 `7292FADF7166E3C456AD1F3FF696AFD5`，136 291 B（+2 228 B；离 390 KB 编译悬崖远）
- **sid：未发**（本机无 NPU/CANN，无判题读数；一切时间都是 `[UNVERIFIED]`）

## 唯一变量（具体到行）

`op_kernel/radius.cpp` → `RadiusCellGroup`，原 L1657–1665 的压实段。

| | 旧 | 新 |
|---|---|---|
| 压实次数 | `3 + 0`：DD 个坐标面各 1 次 `GatherMask` + 1 次下标 `GatherMask` | `1`：只压实 `u.work`（全局点号）→ `u.packed(3)`，**与旧版逐位相同** |
| 坐标来源 | 另外 2 次 `GatherMask`（各 2 048 lane） | 由压实后的点号反算**字节偏移**（点号 − `st` 即该点在 slab 内的 lane 序号，因为 `u.work = serial + st`），再 `DD` 次 `Gather`，长度 = `ag`（候选数向上取 64） |
| permute lane / 迭代（c4，DD=2） | 3 × 2 048 = **6 144** | 2 048 + 2·64 = **2 176**（稀疏）；稠密最坏 2 048 + 2·2 048 = 6 144 = **持平** |
| 新增算术 | — | 6 条 `ag` lane 的 float op（`Adds/Maxs/Mins/Muls/Cast`）+ 5 道 `PIPE_V` |
| 新增 UB | — | **0 字节**（偏移表复用 `u.dist`：盒测与 `CompareScalar` 之后它已死，且不与 `packed` 相叠） |

**等价性论证（为什么逐位相同）**：
候选集合与**顺序**完全由同一张 `CompareScalar` 掩码决定；`GatherMask` 与 `Gather` 都保序，
且 `packed(3)[j] = work[lane_j] = lane_j + st` ⇒ 偏移 `(packed(3)[j] − st)·4` **就是**该点在本 slab 的
`plane(d)` 里的字节位置 ⇒ `Gather(packed(d)[used], plane(d), off, 0, ag)` 落点与旧 `GatherMask` 逐槽相同。
尾部 `[count, ag)` 是上一 packet 的残留（点号更早 ⇒ 偏移为负），用 `Maxs(0)/Mins(len−1)` 钳进合法区间，
保证 `Gather` 不越界；这些 lane 位于 `used` 之外，**永远不会被精确复核消费**（`RadiusCellExact` 的上界是 `used`）。

## 为什么不是已闭方向

`AGENTS.md` §0.5 关闭的是「造表向量化 / blockDim / 屏障纯删 / 写端攒批 / FMA / fp16 打包 / 块级 AABB / 一维 F2 桶 / 标量 qgrid」，
**没有一条涉及 `RadiusCellGroup` 的压实 op 数**。`build/probe-residual/REPORT.md` 的补丁级路线也没碰过这里
（它动的是 Exact 的算术链与写回）。⇒ 本条是新的。

## 预期增益 + 预登记判据（`[UNVERIFIED]`）

依据：`build/pb2/DIAG.md` §2 的实测单价（permute ≈ 1.19 cycle/lane、算术 0.156、固定项 40、屏障 100）。
c4 每核 40 次迭代（4 格 × 10 slab），删掉 3 968 permute lane/迭代 ⇒ **−158 000 cycle/核 ≈ −88 µs**；
外加 5 道 `PIPE_V` 的代价已计入。

| 读数 | 预期 | 反证条件（一回来即判） |
|---|---|---|
| c4 | **585 → ≈ 497 µs**（−15%） | c4 ≥ 560 ⇒ permute 不是建候选的 78%，`DIAG.md` §2 模型被推翻，**立即停线** |
| c5（DD=3，4 次压实 → 1+3） | −10~14% | 无变化 ⇒ `Gather` 的固定价 >40 cycle，模型需重标 |
| c1/c2/c7/c8（走 grid 臂，不经本段） | **±0.2 µs 不动** | 动了 ⇒ 有 UB 布局/顺带改动，不是机制兑现，作废重做 |

## 本地门禁（四道全绿，均为 `[VERIFIED-LOCAL]`，只证语义不证性能）

| 门 | 命令 | 结果 |
|---|---|---|
| cells 臂套件 | `python -B build\_suite_cells.py v1010-cellcmpt1` | **PASS 8/8**（A 标量链 vs B 向量臂逐字节相同） |
| vec 套件 | `python -B build\_suite_vec.py v1010-cellcmpt1` | **PASS 29/29** |
| golden 对拍 | `python -B build\_golden_cmp.py v940-c2vec v1010-cellcmpt1` | **PASS 8/8 逐字节相同** |
| 预火焰 / 类型转换 lint | `_prefire_check.py`（0 err / 0 warn）、`build\freesmall-tabfloat\lint_aicore_cast.py`（0 err / 1 file） | **PASS / OK** |

## ⚠️ 覆盖声明（必读）

**新分支只在 `RadiusCellGroup` 内，只有走 cells 臂的用例会执行它。** 本地 8 个 cells 用例
（`_suite_cells.py`：c4like-k64 / dense64 / k8 / k128 / d3-k32 / c5like-f16-k64 / c5like-f16-d2 / ign-k16）
**8/8 全部进 cells 臂、全部真实执行了新压实段**（含 `DD=3`、FP16、稠密、`ignore_same_index` 四种边界）。
`_suite_vec.py` 的 29 个用例 `m ≤ 97`、`armWorth` 为负 ⇒ **一次都不进 cells 臂，对新分支零覆盖**（与父包相同）。

## 残余风险（本机无法排除）

1. `Gather` 的偏移表**非严格单调**（尾部被钳成重复值）——本仓已真机跑过的 `Gather` 表都是严格递增。语义上无问题，但无实测先例。
2. 本包**未测** `ag` 落在 64…2 048 之间的中间情形（稠密 fixture 会走到），只有语义保证。
3. 五个新增 `PIPE_V` 是「相邻 UB 读写」纪律的最小插入；若真机显示同步代价异常，可先删 `Maxs/Mins`（改由 `packed(3)` 的 `-1` 填充保证非负）再试。
