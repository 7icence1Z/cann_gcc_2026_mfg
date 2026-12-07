# v470-c3row0vec —— row0 改由 chunk 头向量预铺（c3 专项，未发）

> 本文件是**草稿**：包在 `build/research/c3v2/pkg/`（`ops/` 一个字节都没写）。
> 由 `python -X utf8 -B build\research\c3v2\mk.py` 生成，锚点断言全过。
> **sid：未发**（本包没上过判题平台；包内只写自己这一炮，无 sid 可写）。

## 1. 血统

| 项 | 值 |
|---|---|
| 基线包 | `ops/radius/v464-burstgrid`（当前最好，真机 **8/8 Pass，均分 22.82**） |
| 基线内核 md5 | `CF49929E86115BD354184C9C9BB9656B`（107 358 B，1 716 行） |
| 本包内核 md5 | `DBA9BEE71B05E3D242FEE848CB0C8163`（109 642 B，1 751 行，**+2 284 B**，其中 ~2.2 KB 是注释） |
| 唯一变量 | `RadiusGridScan<DD,FP16>` 的 burst 攒批缓冲里 **row0 由谁填** |

## 2. 唯一变量（具体到行）

v464 的命中路（`RadiusGridScan` 内，源码 L1284）每个命中做一次 `RadiusPut2` ⇒ burst 时
`sk.Put(s, vi, vj)` ⇒ **两条 UB 标量写**：`u0.SetValue(t, vi)`（row0 = 查询号）和 `u1.SetValue(t, vj)`。

本包把 **row0 那一条**挪走：chunk 头按查询一次 `Muls`，把 int64 阶梯值 `(qbase+q)` 铺满
`[q*kk, q*kk+kk)`，于是命中路只剩 `u1.SetValue`：

```cpp
// chunk 头（每 chunk 一次，c3 只有一个 chunk）
for (int64_t qi = 0; qi < nq; ++qi)
    Muls(r0i[2 * qi * kk], p32, (int32_t)(qbase + qi), (int32_t)(2 * kk));
// 命中路
if (sk.pre0) { sk.u1.SetValue((uint32_t)(s - sk.ubase), vj); return; }
```

- `r0i = sk.u0.ReinterpretCast<int32_t>()`，`p32 = p64.ReinterpretCast<int32_t>()`，`p64` 里 128 个
  int64 全写 1 ⇒ int32 视图就是 `[1,0,1,0,…]` ⇒ `Muls` 之后 int64 槽 = `(qbase+qi, 0)`。
- **逐位等价**：与基线逐槽 `u0.SetValue(t, vi)` 写出的 int64 值完全相同（`vi ≥ 0` ⇒ 高 32 位本来就是 0）。
- 空槽尾段（源码 L1301）照旧走 `RadiusPut2`（它本来就写两行 `(-1,-1)`），且它在**预铺之后**执行、
  恒覆盖 `[cs, kk)` ⇒ 覆盖顺序正确（预铺在前、尾段在后）。

### 为什么不是已封方向

| 已封 | 本包为什么不是它 |
|---|---|
| **写端挪前/预填到 GM**（v465 判负：c3 +6.84 µs） | 本包**没有新增任何 GM 写、没有新增 DMA**，也不做跨核预填区间；只换 UB 里同一块缓冲的填充者。v465 的两条翻车机理（跨核预填重叠、MTE3↔S 缺同步）**结构上不存在**。 |
| **造表向量化**（v466 在排，同 `oIX` 位置 3 次 RE） | 不碰 `oIX` / `ix64`，造表段一行未动。 |
| **额外 API** | `Muls(LocalTensor<int32_t>, LocalTensor<int32_t>, int32_t, int32_t)` 这一行**逐字来自 `v465-row0dma`**（真机 8/8 Pass，同位置：`RadiusGridScan` 内、`ubEnd` 之后的槽位）；`ReinterpretCast` / `SetValue` / `SetFlag<HardEvent::V_S>` 全是本包已有形态。**没有新 API 名、没有新签名。** |
| **屏障舞**（`BARRIER_INVENTORY` 判"4 对都不可删"） | 唯一的同步是 chunk 头一对 `V_S`（V 铺 → S 空槽尾段），不是热环里的屏障。 |

### fail-closed（关键）

```cpp
sk.pre0 = bs && (kk > 0) && (kk <= (int64_t)PATMAX);   // PATMAX = 128 ⇒ 2*kk <= 256 道
```

任一条不满足 ⇒ `RadiusPutHit` **逐字回 v464 的 `RadiusPut2`**（两行都写）⇒ 那些格子与 v464 语义逐字节相同。
c3（DD=2 · fp16 · kk=64 · 每核 30 条查询 · nslot=1 920 ≤ WSLOT=4 096）是 `pre0` 为真的那一格。

## 3. 本地语义门禁（已跑，可通过）

原脚本 `build\_suite_vec.py` 把包路径**硬编码**成 `ops/radius/<PKG>/op_kernel/radius.cpp` 并 `assert`，
**没有** `--pkg-dir` / 环境变量覆盖口 ⇒ 无法对暂存包用，且硬规则不许写 `ops/`。
⇒ 用 `build/research/c3v2/semcheck.py`：逐段复用 `build/research/2dtile/ab2dt.py` 的
`SHIM`（shim2dt.h，`Gather/GatherMask/CompareScalar/WholeReduceMax/Cast/Mul/DataCopyPad` 都是真语义）、
`DRV`、`SIM.PRELUDE/HELPER/HALF_REF/extract_core`、`case_of`、`run`、`GXX`，只改 `KERNEL` 与用例表。

```
python -X utf8 -B build\research\c3v2\semcheck.py
== c3v2 语义套件  ...\build\research\c3v2\pkg\op_kernel\radius.cpp  (31 个用例 × 2 列) ==
...
  c3true-d2-f16-k64      A==B: True
  c3true-d3-f16-k64      A==B: True

RESULT: PASS   (0 个用例不一致 / 共 31)
```

用例表 = 常设 29 格原样照抄 + **新增 2 格 c3 真形状**（`n=5800 m=1210 D=2 K=64 fp16 r=100`，`bn=40`）。

### 变异实验（证明"PASS"不是空跑）

`bn=1` 时 `nq = min(m,QM=512) = 512` ⇒ `nslot = 32 768 > WSLOT` ⇒ `bs` 假 ⇒ **burst 路根本不进**，
A==B 是废话。所以 c3 真形状必须 `bn=40`（真机就是 40 核 ⇒ 每核 30~31 条查询）。
用「把 row0 写成 `i+1`」的故意错包验证门禁灵敏度：

| 内核 | bn | 结果 |
|---|---|---|
| 错包（`qbase+qi+1`） | 1 | `A==B: True`（**进不了 burst 路 ⇒ 门禁对它是瞎的**） |
| 错包（`qbase+qi+1`） | **40** | **`A==B: False`，首个差异 @ offset 6** = row0 第一个槽 |
| 本包 | 40 | `A==B: True` |

⇒ 预铺**真的执行**、真的落到 GM row0、且门禁对"差 1"是敏感的。

## 4. 预期与预登记判决

`[UNVERIFIED]`（无 NPU、无判题额度，以下全部是**预期值 + 依据 + 反证条件**）

| 项 | 值 |
|---|---|
| 干掉的活 | 每核 1 936 次 UB 标量 `SetValue`（row0 那一半） |
| 加回的活 | 128 次标量 `SetValue`（模板，每 chunk 一次）+ 31 次 `Muls`（128 道）+ 1 对 `V_S` ≈ **0.5~0.8 µs** |
| 依据（上限） | v464 自己把每槽 2 次 **GM 标量写**换成 2 次 **UB 标量写**，真机只读到 **−4.320 µs = −2.2 cyc/槽**（75.600 → 71.280）⇒ 单次 UB `SetValue` 在本位置的等效价 **≤ 1.1 cyc/槽** ⇒ 去掉一半**上限 −1.07 µs**（1936 cyc） |
| 依据（下限） | 命中环是**标量串行链**（`sel.GetValue` → 地址 → 写），少一条写不缩短依赖链 ⇒ 可能 ≈ 0 |
| **净预期** | **−0.5 ~ −3.5 µs**（c3 71.280 → 67.8~70.8）；分 `[36.66 → 37.0~38.9]`；**均分 +0.04 ~ +0.28** |

**本包不是"能过发炮门"的包（门 = 均分 > +0.5）。它值一发的前提是和另一个正期望动作打包**
（当前唯一候选 = `v466-tabvec`，它自己的预期是 c3 −5 µs / 均分 +0.31~+0.40；两者机理不相交、都可叠加）。

### 预登记判决（真机读数 → 动作）

| c3 读数 | 判决 |
|---|---|
| **71.3 ± 2.4% 内不动**（67.5~73.0） | 每槽 UB 标量写**不是**成本（≈1 cyc 且与扫描重叠）⇒ **⑤ 命中环只剩 `sel.GetValue` + 控制流**，R1/R2 这条线**关闭**，别再修命中环，转"一次 `DataCopyPad` 的散点写"那条（`dstStride=4` 形态） |
| **≤ 69.0 µs**（−2.3 以上） | UB 标量写有真价（≈≥2 cyc/次）⇒ 命中环 ⑤ 的 23.9 µs 里"逐槽标量落地"占大头 ⇒ 值得为**把 1 936 次 `sel.GetValue` 也向量化**付一发（需要 `DataCopyPad(dstStride)` 或 int64 `Duplicate`，都未证） |
| **≥ 73.0 µs（变慢）** | 预铺的 `Muls`/模板/`V_S` 比它省下的写更贵 ⇒ 逐槽 UB 写是**最便宜的形态**，⑤ 整条线封死 |
| 任何 **WA / RE** | 立刻回退本包；`Muls` int32 在 `oW0` 位置有毒（与 `oIX` 位置之罪同型），记进"位置有罪"台账 |

⚠️ c3 单发噪声 **±2.4%（±1.7 µs，同字节重发实测）**、跨包（代码布局改变）可到 ±10%
⇒ 上面三档**只有第一档和第三档可信**，中间档（−2.3 µs）与噪声不可分 ⇒ 不要把"−2 µs"当机制成立。

## 5. 复核命令（一字不差）

```
python -X utf8 -B build\research\c3v2\mk.py          # 重新生成 pkg/ + 锚点断言
python -X utf8 -B build\research\c3v2\semcheck.py    # 31 格 × 2 列 逐字节对拍
```

若要在 `ops/` 里立包（由验收方做）：`pkg/` 整目录复制为 `ops/radius/v470-c3row0vec/`，
内核 md5 应为 `DBA9BEE71B05E3D242FEE848CB0C8163`，并把本文件放进包内当 `NOTES.md`。
包改名后 `_suite_vec.py` 就能跑（它只认 `ops/radius/<包名>`）。
