# v2076-c4c5-design-a —— Stage 5 批宽 **4 → 8**：`nb` 次 `GatherMask` 压成**一道** V→S，尾批按实际余数成批

> 一句话（**Design A**，出自 `audit-c4-5x-wall` 审计）：c4 阶段 5 的墙不是算术，是**每查询一次 V→S**
> ——父包在 `spOK` 快径里**对每一条查询**发「`GatherMask` → 标量回读计数 → `PipeBarrier<PIPE_ALL>`」，
> 而 c4 的 spOK 命中率是 **98.6 %**（本机 40 线程读数 `spok=256 / nosok=0`），每格 ≈25 条查询
> ⇒ **一个格就付 ≈25 道 V→S**。
> 本包把批宽上限 **4 → 8**，并把批内 `nb` 次压实合并成 **两趟**：
> **Pass 1** 全部 `GatherMask` 写进互不重叠的 `u.hits[tq*as]` 切片 → **一道** `PIPE_ALL`；
> **Pass 2** 全部 `Cast(u.row32[tq*kk8] ← 切片)` → 一次 `SetFlag/WaitFlag<HardEvent::V_S>` 之后
> **一道** `PIPE_ALL` → 一次批量 `Cast(row64 ← row32, nb*kk8)`。
> **算术、排序、写回、装池一字未动**，40 线程 A/B 逐字节相同（51/51 用例）。
> ⚠️ **c5 腿在这套 UB 布局下结构上无收益**，见 §6 —— 本包**不自称** c4+c5 双赢。

---

## 0. 血统与指纹

**父包（唯一底座）：`ops/radius/v2074-c5-slab-c4-wb/`**。本包 = 父包整目录复制后，
**只改 `op_kernel/radius.cpp` 一个文件**（其余 3 个源文件 + 4 文件结构的 md5 逐字不变）。

| 文件 | 本包字节 | md5 | 与父包的关系 |
|---|---|---|---|
| `op_host/radius.cpp` | 19 091 | `44e286f74326b895d7503961bce630d6` | **逐字相同** |
| `op_kernel/radius.cpp` | 255 278 | `f7cceef6c968df563ede2b9dc5643463` | **唯一改动文件**（父包 251 152 / `28dff6d61edea365b179b218259854d4`） |
| `op_kernel/radius_tiling.h` | 1 562 | `1036a15004028cf2b3069319c56a7618` | **逐字相同** |
| `op_kernel/tiling_key_radius.h` | 3 430 | `afada4ae46bf3485043760dd0bd40bde` | **逐字相同** |

- **4 文件合计 279 361 B**（父包 275 235 B，**+4 126 B**），预算 `< 399 360 B` ⇒ 余量 **119 999 B**。
- CRLF = **0**（整文件按 `\n` 落盘，实测 `\r\n` 计数 0；`LF = 4 941`）。
- `workspace` 不变（`GetWorkspaceSizes(1)[0] = 0`，host 文件逐字未动）。
- **本包未发炮，无 sid。** 所有时间/收益一律 `[UNVERIFIED]`；`[VERIFIED]` 只用于本机语义门禁。
- **足迹**：仓里只新增两处 —— `ops/radius/v2076-c4c5-design-a/`（本包）与 `build/v2076_gate/`
  （门禁脚本 + 日志，在 `.gitignore` 内）。**冻结区零写入**：`v2072-t11-combo`、`v2074-c5-slab-c4-wb`、
  `v2067-c4c5-2x`、`v2056` 及其它既有包 4 文件 md5 全部复检未变；未执行任何
  `git add / commit / reset / push`；未提交 cannjudge。

血统链：`v2058-t8-halo2d-ycast` → … → `v2067-c4c5-2x`（S5-A 失败、已回滚）
→ `v2070-csr-part` → `v2071-c6-c3-base` → **`v2074-c5-slab-c4-wb`**（装池 DMA 合并）→ **本包**。

---

## 1. 唯一变量：`RadiusGlobalCSR` 阶段 5 的**批宽**（精确到行）

"唯一变量"= 循环控制变量 `nb` 及其派生量。三处协同改动，全部在
`RadiusGlobalCSR<DD,FP16,SyncFn>` 的 `spOK` 批循环里；**没有第四处**。

### 1.1 编译期容量钉死（v2076 L3298–3305，新增 8 行）

```cpp
static_assert(RadiusCsrUB<2>::mskB * 8 >= RadiusCsrUB<2>::pcap, "v2076 DD==2 GatherMask 掩码切片上界");
static_assert(RadiusCsrUB<3>::mskB * 8 >= RadiusCsrUB<3>::pcap, "v2076 DD==3 GatherMask 掩码切片上界");
static_assert(RadiusCsrUB<2>::pcap / 2 <= 2048, "v2076 DD==2 row32 容得下 nb*kk8");
static_assert(RadiusCsrUB<3>::pcap / 2 <= 2048, "v2076 DD==3 row32 容得下 nb*kk8");
```

零运行时代价；把 §3 的三条容量不等式钉成编译期错误，而不是留在注释里。

### 1.2 批宽上限 4 → 8（L4171–4182）

```cpp
// 父包 v2074
if (TbB > 4) { TbB = 4; }
...
int32_t rowBo = (int32_t)(((int32_t)RadiusCsrUB<DD>::pcap / 2) / kk8);
if (rowBo < 1) { rowBo = 1; }

// 本包 v2076
if (TbB > 8) { TbB = 8; }
...
int32_t rowBo = ...;                 // 不变
if (rowBo < 1) { rowBo = 1; }        // 不变
if (TbB > rowBo) { TbB = rowBo; }    // ★新增：让「int64 行缓冲」成为硬上限（§3 ②）
```

`rowBo` 的值（钉死，不随 shape 漂）：

| 配置 | `kk8` | `pcap` | `rowBo = (pcap/2)/kk8` | `TbB` 上界 |
|---|---|---|---|---|
| DD=2, k=64（**c4 主靶**） | 64 | 4 096 | **32** | **8** |
| DD=3, k=64（**c5 主靶**） | 64 | 2 048 | **16** | **8** |
| DD=2, k=512 | 512 | 4 096 | 4 | 4 |
| DD=2, k=2048 | 2 048 | 4 096 | 1 | 1 |
| `kW`（`k%8≠0`, `rst≤32`） | ≤32 | — | 64 | 8 |

⇒ `rowBo >= 8` 在 c4/c5 两条主靶上成立；k 大到 2 048 时 `TbB` 被钳回 1（与父包行为一致，`halo-c4-k512-d2` 的
阶段 6 读数 `tb=4:1000` 佐证 `rowBo=4` 真的在钳）。

### 1.3 尾批按实际余数成批（L4187–4198，A1-b）

```cpp
// 父包 v2074
int32_t nb = ((qm - q) >= TbB) ? TbB : 1;      // ★余数一律拆成 nb=1，一条一条走
...
if (nb > 4) { nb = 4; }

// 本包 v2076
int32_t nb = (qm - q < TbB) ? (qm - q) : TbB;  // ★7 条余数 ⇒ 1 个 nb=7 批
if (nb > rowBo) { nb = rowBo; }
if (nb < 1)    { nb = 1; }
if (nb > 8)    { nb = 8; }
#ifdef RADIUS_PROBE
RadiusProbeHook(12, nb);                        // 批宽直方图（本包机制证据）
if (nb >= 5) { RadiusProbeHook(13, 1); }        // 批宽真超父包上限 4
if (nb >= 8) { RadiusProbeHook(14, 1); }        // 批宽真顶到 8
if ((nb > 1) && ((q + nb) >= qm)) { RadiusProbeHook(15, 1); }   // 尾批宽 > 1（A1-b 生效）
#endif
```

正确性依据：`as = (al + 255u) & ~255u` **恒为 256 的倍数** ⇒ `w = nb*as` 对**任意** `nb >= 1` 都是
256 的倍数 ⇒ `CompareScalar` / `Mul` / `Add` / `GatherMask` 的 64-lane 对齐要求照样满足，
与 `nb` 取 1 还是 7 无关。（父包只在 `nb ∈ {1, TbB}` 两个值上验过对齐。）

### 1.4 两趟批处理：`nb` 次压实 → **一道** V→S（L4234–4270，A1-a）

```cpp
// 父包 v2074：每个 tq 都「GatherMask → 读计数 → PIPE_ALL → Cast」⇒ nb 道 V→S
for (int32_t tq = 0; tq < nb; ++tq) {
    GatherMask(u.hits, ..., (uint32_t)as, ...);          // 每条查询都把 dst 写回 u.hits 起点
    PipeBarrier<PIPE_ALL>();
    const int32_t nhx = (int32_t)nhArr? ... ;            // ★标量回读（V→S）
    ...
    Cast(u.row32 + tq*kk8, u.hits.ReinterpretCast<float>(), ...);
    PipeBarrier<PIPE_ALL>();
}

// 本包 v2076：两趟
int32_t nk2[8]; int32_t nkA[8];                          // ★[4] → [8]
uint64_t nhArr[8];                                       // ★[4] → [8]
for (int32_t tq = 0; tq < nb; ++tq) { nk2[tq] = 0; nkA[tq] = 0; }
// ---- Pass 1：nb 次 GatherMask，dst 切片互不重叠（偏移 = 256 int32 = 1 024 B = 32 B 的整数倍）
for (int32_t tq = 0; tq < nb; ++tq) {
    GatherMask(u.hits[(uint32_t)(tq * as)], ..., u.msk.ReinterpretCast<uint32_t>()[(tq * as) / 32], ...);
}
PipeBarrier<PIPE_ALL>();                                 // ★一道，盖住本批全部计数写回
// ---- Pass 2：nb 次 Cast + 一次 V_S 之后一道 PIPE_ALL
for (int32_t tq = 0; tq < nb; ++tq) {
    LocalTensor<int32_t> hitT = u.hits[(uint32_t)(tq * as)];     // 本查询自己的压实切片
    const int32_t nhx = (int32_t)nhArr[tq];
    ...
    if (nc8 > 0) { Cast(rw, hitT.template ReinterpretCast<float>(), RoundMode::CAST_NONE, (uint32_t)nc8); }
}
SetFlag/WaitFlag<HardEvent::V_S>(0);                     // ★一次，只等 Pass 2 的 Cast
... 标量 patch [nk2[tq], nkA[tq]) 为 -1 ...
PipeBarrier<PIPE_ALL>();
Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8));   // ★与父包逐字相同（本就批量）
```

- `nb == 1` 时 `tq*as = 0` ⇒ `hitT == u.hits` ⇒ **与父包逐位等价**，这是「父包 51 例全绿」的锚。
- `u.row64()` 是 `u.hits` 的 int64 视图（同一 4 096-float 区域）⇒ 批量 `Cast` 必须排在**所有** `u.hits`
  读之后，本包用 Pass 2 之后那道 `PIPE_ALL` + 原有的批尾 `Cast` 位置保证（§3 ②/③）。
- `nc8 > 0` 守卫：空命中行（`nh == 0`）不再发 `Cast(count=0)`，保留 `Duplicate(-1)` 的结果。

### 1.5 `!spOK` 两路只改切片名（L4276 / L4280 / L4314）

`qsArm` 路的 `Muls(qkf, u.hits.ReinterpretCast<float>(), ...)` 与 `Cast(qpl, ...)` 两处、
以及标量插入路的 `u.hits.GetValue(t)`，统一换成 `hitT.GetValue(t)` / `hitT.ReinterpretCast<float>()`。
在 `!spOK` 路里 `tq` 恒为 0 ⇒ `hitT == u.hits` ⇒ **语义逐字相同**，只为让两条路共用同一个切片表达式。

### 1.6 为什么两处（上限 + 批处理 + 尾批）**不能拆开发**

- 只抬 `TbB` 4→8、不改批处理 ⇒ 每批仍逐查询串行发 `GatherMask + PIPE_ALL`，**收益 0**（只是外层少循环几次）。
- 只改批处理、不抬 `TbB` ⇒ `TbB ∈ {1..4}`，c4 主靶 `as=512` 时 `TbB = 4096/512 = 8` 被 clamp 回 4
  ⇒ 单批上限仍 4，**收益 ≈1/2**，且 `nb=8` 的容量论证无从验证。
- 不改尾批公式 ⇒ `qm mod TbB ∈ [2, TbB-1]` 的余数仍被拆成 `nb=1`，c4 主靶 `qn≈25` 时每格剩 1 条（无损失），
  但 `qn≈27` 时剩 3 条 ⇒ 3 道 V→S，把批处理的收益吃掉 3/4（`A-c4-sparse-25757` 的 `8:2986` 与
  `A-c4-empty-r002` 的 `tailN=926` 就是这一类）。

⇒ 三者是**同一个变量 `nb` 的上限 / 批内实现 / 尾批实现**，拆开任一半都是零收益或半收益，
符合 AGENTS 交接规则 5「复合改动必须在 NOTES 里逐条论证为什么不能拆」。

---

## 2. 为什么不是已封方向（逐条对照 AGENTS §0.5 / §0.6）

| 已闭条目 | 它闭的是什么 | 本包为什么不同 |
|---|---|---|
| §0.5-3「`PipeBarrier<PIPE_ALL>`→flags 0.08」 | 闭的是**换原语**；原文明确「一道 ≈ **1.04 cycle**，`v836` 加 2 904 道 ⇒ c4 +0.36 %」 | 本包做的是**减数量**（每批一道，而非每查询一道）；且本包省的**不是屏障本身**，而是它封住的 **V→S 依赖**（`GatherMask` 计数标量回读 = 全链路最贵的同步点） |
| §0.5-5 第 2 款 `v653-bitscan`「每 32 段一次 `GatherMask` + `PIPE_ALL` 不是成本项」 | 那发是 **ms 三格**、**每 32 段**一发（分母是 32 条查询） | 本包是 **µs 格**、每**查询**一发；c4 spOK 命中率 98.6 %、每格 ≈25 条查询 ⇒ 一格的 V→S 从 25 道降到 1 道。分母差一个数量级，结论不可搬 |
| `v2067-c4c5-2x`（S5-A，判题失败已回滚） | 它用 `hrow`/`hi64`（基于 `ccap/2`）与 `cnt` 语义 | 本包**沿用父包 v2074 的 `pcap` 切片 + `nc8` 语义**，逐字保留 `spOK` / `qsArm` / 标量三分支的判据与顺序；只把「N 道 V→S」改成「1 道」 |
| §0.6 / §0.7 已读死的常量旋钮（`NB` 2048/4096、`QM` 512、`segGate` 8192、`blockDim`、`kW`、`segGate` 2048） | 全是 host 侧或跨 stage 的**容量/预算**旋钮 | 本包**一个都没动**（host 文件逐字未动） |
| §0.5-1 造表向量化、§0.5-2 启动/入口、§0.5-4 写端攒批 | 各自独立 | 本包不碰造表、不碰 blockDim、不碰写端（`DataCopyPad` 段逐字未动） |

---

## 3. 容量证明（三条，全部编译期钉死）

记 `pcap`：DD=2 → 4 096、DD=3 → 2 048；`as ≤ pcap`（装池闸 `al64 <= pcap` 在 L4102 已保证）；`kk8 = rst`。

1. **池 / 临时缓冲**（`u.dd`、`u.tmp` 各 `pcap` 个 float，`u.ppx/ppy/ppz`）
   `nb*as <= TbB*as <= pcap` ⇒ 批内 `CompareScalar` / `Mul` / `Add` / `GatherMask` 的 dst 都不越界。
   `u.hits` 切片偏移 `tq*as`，`tq <= nb-1`，最远写到 `(nb-1)*as + as = nb*as <= pcap`。✔
2. **掩码切片**：`u.msk` 只有 `mskB = 512 B = 128` 个 `uint32` 字。第 `tq` 片从字
   `(tq*as)/32` 起读 `al/32` 字（`GatherMask` 按 32 位字读掩码），末尾 `<= ((nb-1)*as)/32 + al/32 <= pcap/32 = 128`
   ⇒ 恰好等于 `mskB`，由 `static_assert(mskB * 8 >= pcap)` 钉死（512/8·8 = 4096 = pcap）。✔
3. **int64 行缓冲**：`u.row64() = u.hits.ReinterpretCast<int64_t>()` ⇒ 只有 `pcap/2` 个 int64。
   批量 `Cast` 写 `nb*kk8` 个 int64 ⇒ 需 `nb*kk8 <= pcap/2`，由运行期 `rowBo = (pcap/2)/kk8` 与新增的
   `TbB = min(TbB, rowBo)` 钳死；同时 `u.row32` 固定 2 048 个 int32，需 `nb*kk8 <= 2048 ⇐ pcap/2 <= 2048`，
   由 `static_assert(pcap/2 <= 2048)` 钉死。✔

⇒ 三条都是**不等式**，不是"跑出来没炸"。DD=2 / DD=3 各一组 `static_assert`，改 `pcap`/`mskB` 会立刻编不过。

---

## 4. 用例表（51 例）与三密度纪律

门禁基座 = `build/v2056_gate/test_v2056.py`（40 线程真同步 A/B：A 列 = 出厂标量链 `bn=1`、
B 列 = `bn=40` 且每线程一份私有 shim UB；两列 `.bin` 逐字节比）＋ v2074 的 30 例
（c4/c5 真形状、`kW` 档、光环 T9、向量前缀和、fail-closed）＋ **本包新增 21 例**：

| 组 | 用例 | 目的 |
|---|---|---|
| c4 判题真形（D=2 / fp32 / n=20480 / k=64 / **m=25757**） | `A-c4-real-25757`(r=.126) `A-c4-sparse-25757`(.10) `A-c4-dense-25757`(**2.0**) `A-c4-ign-25757`(ignSame) `A-c4-hot-25757`(热簇) | 三密度纪律（`r ∈ {.1,.126,2.0}`，AGENTS §0.0）；`r=2.0` 两格一致 fail-closed，与既有 `degenerate-bigr` 同口径 |
| c4 边界 | `A-c4-empty-r002`（空命中行 `nh==0`，`tailN=926`）`A-c4-fullhit-k32`（满命中行 `nh>=k`，整格跳批） | `nc8>0` 守卫与「池装不下 ⇒ 不走批循环」两路 |
| c4 `qn` 尾档 | `A-c4-m1280-qn1`(qn≈1) `-qn2-2048` `-qn3-3072` `-qn5-5120` `-qn7-7168` `-qn15-15360` `-qn17-17408` `-m1024-nofit` | `nb` 取遍 1..8、尾批余数取遍 1..7、以及 `m=1024` 的 40 核一致 fail-closed |
| c5 判题真形（D=3 / n=61440 / k=64 / **m≈5148**） | `A-c5-sparse-5148`(.05,f16) `A-c5-med-5148`(.10,f16) `A-c5-dense-5148`(**2.0**,f16) `A-c5-ign-5148`(.126,f32+ignSame) `A-c5-qn1-f16`(m=3072) `A-c5-m1024-nofit` | 同上，外加 fp16 / fp32 两 dtype |

**⚠️ 覆盖率诚实声明（两条，都是 AGENTS §0.8-5 那个坑）**：

1. `A-c5-sparse-5148`(r=0.05) 与 `A-c5-med-5148`(r=0.10) 的 PROBE 行**逐字相同** ⇒ 本机在 D=3 稀疏档
   **`r` 没有梯度**，这一对**不算两条独立证据**（等同 `r=0.1` 与 `0.126` 命中集相同那件事）。
2. `A-c4-empty-r002`(m=6144) 与既有 `halo-c4-r005-d2`(m=6144) 只差 `r`，同理不算两条。

**与 v2074 的 30 例的关系**：那 30 例逐字保留（含 T9 光环关闭 / cid 缓存双向 / 向量前缀和 40/40 /
`kW` 8 进 4 退），本包的 21 例是**追加**，不是替换 ⇒ 回归面没有被削减。

---

## 5. 门禁读数（本机，`[VERIFIED-语义]`；**无 NPU，性能一律 `[UNVERIFIED]`**）

### 门 1｜prefire（静态体检，父包差分模式）

```
$ python -X utf8 -B build/_prefire_check.py --parent=ops/radius/v2074-c5-slab-c4-wb ops/radius/v2076-c4c5-design-a
差分：新增/改动 55 行（父包 v2074-c5-slab-c4-wb）
[OK  ] v2076-c4c5-design-a  (0 err / 0 warn)
RESULT: PASS（可发）
```
（无 `--parent` 只体检模式同样 0 err / 0 warn；4 文件 279 361 B < 399 360 B；CRLF = 0。）

### 门 2｜40 线程真同步 A/B 逐字节 + 探针（`build/v2076_gate/`）

```
$ python -X utf8 -B build/v2076_gate/gate_v2076_csr.py
[0/3] RadiusCsrPrefixVec 单元测试  → PASS（160 组：C/DD/分布/UB 预填）
[1/3] prefire check                → PASS（0 err / 0 warn）
[2/3] 51 例 40-thread A/B          → 51/51 A==B 逐字节相同、ok=40/40（或一致 0/40）、
                                     nqsum==m、unwritten=0/0、viol=0
RESULT: PASS
```

日志：`build/v2076_gate/log_gate_utf8.txt`（逐例一行 + 每例 PROBE 行）。判据逐例为：
`A==B` **且** `ok == (40 if hit else 0)` **且** `nqsum == m` **且** `unwritten0/1 == 0` **且** `viol == 0`。

### 门 3｜**机制证据**：批宽真的从 4 涨到 8（这一项是本包唯一能自证"新代码真跑了"的东西）

探针 id=12 把阶段 5 的 `nb` **按原值**记进 `g_pbq[24]` 直方图（`RADIUS_PROBE` 下才有，判题源里是死码）。
本机 40 线程读数（`stage5_nb:` 即直方图，`b5`/`b8`/`tailN` 为 id=13/14/15）：

| 用例 | 阶段 5 `nb` 直方图 | `b5` | `b8` | `tailN` |
|---|---|---|---|---|
| `A-c4-real-25757` ★主靶 | `1:53 2:50 3:49 4:724 5:3531 6:4 7:6 8:605` | 4 146 | **605** | 204 |
| `A-c4-sparse-25757` | `1:51 2:44 3:55 4:55 5:149 6:44 7:48 8:2986` | 3 227 | **2 986** | 349 |
| `A-c4-ign-25757` | `1:37 2:60 3:60 4:683 5:3475 6:13 7:5 8:650` | 4 143 | **650** | 225 |
| `halo-c4-real`（v2074 既有） | `1:54 2:52 3:45 4:400 5:3153 6:8 7:10 8:562` | 3 733 | **562** | 202 |
| `A-c4-qn17-m17408` | `1:64 2:45 3:27 4:403 5:2434 6:10 7:5 8:412` | 2 861 | **412** | 192 |
| `A-c4-m1280-qn1` | `1:52 2:48 3:40 4:58 5:129 6:10 7:5 8:5` | 149 | 5 | 203 |
| `A-c4-empty-r002` | `1:95 2:89 3:94 4:145 5:173 6:163 7:154 8:261` | 751 | 261 | **926** |
| `kW-k17-n4k-m32k`（`k%8≠0` 真进 CSR） | `1:35 2:30 3:34 4:32 5:31 6:30 7:28 8:3989` | 4 078 | **3 989** | 348 |
| `kW-k25-n4k-m16k` | `1:47 2:52 3:59 4:45 5:56 6:52 7:44 8:1872` | 2 024 | **1 872** | 353 |
| `c5-d3-f16-n61k`(m=5120) | `1:4656 2:221 3:2 4:4` | 0 | 0 | 49 |
| `A-c5-ign-5148` | `1:4706 2:207 4:7` | 0 | 0 | 55 |

（"门 3"的断言：`b8 > 0` 在 5 个 c4 主靶上必成立；`b5 > 0` 覆盖 >= 5 例；`tailN > 0` 覆盖 >= 5 例；
直方图键必须全部落在 `1..8`（`nb>8` 若写漏这里立刻爆）。**实测：`b5` 覆盖 28 例 / `b8` 覆盖 27 例 /
`tailN` 覆盖 37 例 / 全部 40 个进批循环的用例直方图键 ⊆ [1,8]**，通过。）

⇒ `A-c4-real-25757` 一个用例里 `nb ∈ [5,8]` 就是 **4 146** 次，`nb=8` **605** 次 ⇒ 父包"上限 4"下这
4 146 次全是 ≤4 的小批；`nb` 从未越 8。**`kW` 档（`k%8≠0`，`rst ≤ 32`）受益最大**（`rowBo = 64` ⇒
`TbB` 全额 8，`8:3989 / 8:1984`），这条是父包上限 4 时被压得最狠的一档。

---

## 6. ⚠️ c5 腿：在本套 UB 布局下**结构上无收益**（本包最重要的负面发现）

`TbB = pcap / as`，而 `as = ceil(al/256)*256` 由**装池实数** `al` 决定：

| 格 | `pcap` | 主格 `used`（本机 40 线程读数） | `as` | **`TbB`** |
|---|---|---|---|---|
| c4（D=2） | 4 096 | 448 / 512 / 704 | 512 / 768 | **8 / 5** ✔ |
| c5（D=3） | **2 048** | **1 472 / 1 088 / 1 152** | **1 536 / 1 280** | **1 / 1** ✘ |

`c5-d3-f16-n61k`(m=5120) 的直方图 `1:4656 2:221 3:2 4:4` ⇒ **95.3 % 的批次 `nb = 1`**，
`A-c5-ign-5148` 更是 `1:4706`（97.7 %）。`nb = 1` 时本包与父包逐指令等价（`tq*as = 0`）⇒
**Design A 的批处理与尾批公式对 c5 的期望收益 ≈ 0**（只剩 `tailN=49/55` 这点尾批余数）。

⇒ 本包**预登记**：c5 **只期望 ≤ 2 %**；`audit-c4-5x-wall` 里「c5 199 → 150 µs」这一半，
**不**由本包承担，需要另立设计（要动 `pcap`/UB 布局或 c5 的分格方式，不是本包变量）。
判题若真的看到 c5 大幅下降，先怀疑窗口（AGENTS §0.6 第 6 条：c2 同码可漂 18 %），不要当成机制兑现。

---

## 7. 预登记判据（**发炮前写死**，事后不许改）

`[UNVERIFIED]`：本机无 NPU，下列时间全部是**预期值**，兑现与否只能靠判题机逐格读数。

| 格 | 基线（v2074 判题读数） | 本包预期 | **兑现判据** | **反证 / 回滚条件** |
|---|---|---|---|---|
| **c4** | 439 µs 量级 | **< 400 µs**（Design A 目标 < 330） | 判题 c4 **< 400 µs** 且 c5/c3/c6/us4 不退化 | c4 **>= 430 µs**（改善 < 2 %，落在 AGENTS §5-3 的噪声下界之下）⇒ 机制未兑现，**回滚** |
| **c5** | 199 µs 量级 | 见 §6：**只期望 ≤ 2 %** | c5 **< 195 µs** 才算"意外兑现" | 不许把 c4 的收益记到 c5 头上，也不许据此写"Design A 双赢" |
| c3 / c6 / us4 | 各自现行 | **0 机制收益、0 机制风险**（这三格**不进** `RadiusGlobalCSR`：cells 臂 vs grid 臂，AGENTS §0.4） | 逐格 µs **不低于基线 −1 %** 且 8/8 Pass | 任一格退化 > 1 % ⇒ 按 AGENTS §5-5「加代码会惩罚没碰的 shape」处理，**回滚**（本包只加了 +4 126 B） |
| 全体 | — | — | 8/8 **Pass** | 任一格 **RE / WA ⇒ 无条件回滚**（不管快多少，AGENTS §9 第 ⑨ 条） |

**为什么 c4 的判据敢写 < 400**：本机机制证据（§5 门 3）证明 c4 主靶 `nb` 真的到 8、`b5` 次数是
"每核每格一次"量级（4 146 次 / 1024 格 / 40 核 ⇒ 每格每核 ≈0.1…0.4 次，说明批宽替换真的在发生），
而父包在这些位置上付的是 `nb` 道 V→S。剩下的不确定性只有「一道 `PIPE_ALL` 与一次 `V_S` 的实测价」。

**为什么判据卡在 430 而不是 439**：AGENTS §5-3「不要预测 Δ<2 % 的收益」，439×0.98 ≈ 430。低于这个数
读不出来，高于这个数就是没兑现。**不允许**事后把判据放宽到"只要不退化就算成功"。

---

## 8. 未验证项与已知风险（逐条）

1. **性能全部 `[UNVERIFIED]`**：本机没有 NPU/CANN，只有 CPU stub + shim。所有 µs 都是纸面。
2. **`A == B` 只证明语义**（AGENTS §7「仪器现状」）：40 线程 shim 逐字节相同 ≠ 真机不炸。
   尤其 32 B 对齐这条，本地 shim **没有对齐模型**（`ACL error 507035` 类）——本包的 `tq*as` 切片偏移
   恒是 1 024 B 的整数倍、基址 32 B 对齐，这是**算出来的**，不是本地验出来的。
3. **`row64` 与 `hits` 的别名**是父包就有的做法，本包把 `hits` 的读从"每 tq 立刻读"改成"分两趟"，
   依赖 `PIPE_ALL` 把 Pass 2 的 `Cast`（写 `row32`）与批尾 `Cast`（写 `row64`= `hits` 区）隔开。
   这条在本地只能靠"结果逐字节相同"间接验；真机上若 `PipeBarrier<PIPE_ALL>` 的语义不够强，
   症状会是 c4 的 WA（不是变慢）——**这是本包的 #1 风险**，也是判据里"RE/WA 无条件回滚"的原因。
4. **`spOK` 命中率 98.6 % 是本机 shim 读数**，判题数据是稀疏 fixture（AGENTS §0.0「命中率 10~20 %」）。
   若判题 c4 的 `used` 分布比本机大（`as` 到 1 280），`TbB` 会掉到 3 ⇒ 收益按 `4→8` 打折到 `4→3`。
   §6 的 c5 分析就是这条风险的活样本。
5. **`nb > 8` 的容量余量只有 0**：`TbB=8`、`as=512` 时 `nb*as = 4 096 = pcap` 恰好用满。
   任何把 `pcap` 调小、把 `mskB` 调小的后续改动都会**先撞这 4 条 `static_assert`**（这是有意设计的）。
6. **本包未发炮**，无 sid。台账里不许出现任何借用的 sid。

---

## 9. 与父包 `v2074-c5-slab-c4-wb` 的关系（一句话）

父包把**装池 DMA 扇出**（108→≤36 / 27→≤9 每格）压下去了；本包不动 DMA，压的是它下游的
**V→S 同步次数**（每查询 1 道 → 每批 1 道）。两者正交，可以叠加，本包复用了父包全部 30 个回归用例。

---

## 附 A. 父包 `v2074-c5-slab-c4-wb` 的 `NOTES.md` 原文

> 以下整段是父包 `NOTES.md` 的原样拷贝（md5 `9aaa0d0ee8abe2631823d845150cf2b7`），
> **只把所有标题降了一级**（`#` → `##`），其余一字未动。它描述的是**父包**的改动，
> 本包在其之上只做了 §1 那三处；读它时请把"本包"理解为 `v2074`。
