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

## v2074-c5-slab-c4-wb —— Stage 5 邻域装载：逐格 DMA → **x 方向连续段**一次 DMA

> 一句话：本题 c4/c5 的 **#1 周期黑洞是"装池 DMA 扇出"**（`c5` 每格 108 发、`c4` 每格 27 发，
> 每发只 96–246 B）。本包把同一 `(z,y)` 行上 `x∈[cx-1, cx+1]` 的 1~3 个格**合成一次 `DataCopyPad`**
> ⇒ 装池 DMA 数 **3D 108 → ≤36 /格、2D 27 → ≤9 /格**，装载字节数一字不变，`A == B` 逐位相同。
> 唯一变量就是"装载粒度"，**不动算术、不动排序、不动写回**。

---

### 0. 血统与指纹

**父包（唯一底座）：`ops/radius/v2071-c6-c3-base/`**（本包 = 父包 4 文件整目录复制后只改
`op_kernel/radius.cpp` 一个文件的 Stage 5 装池循环）。

| 文件 | 本包字节 | md5 | 与父包的关系 |
|---|---|---|---|
| `op_host/radius.cpp` | 19 091 | `44e286f74326b895d7503961bce630d6` | **逐字相同** |
| `op_kernel/radius.cpp` | 251 152 | `28dff6d61edea365b179b218259854d4` | **唯一改动文件**（父包 249 706 / `f127c655fb8e79f970a43160fe92ad39`） |
| `op_kernel/radius_tiling.h` | 1 562 | `1036a15004028cf2b3069319c56a7618` | **逐字相同** |
| `op_kernel/tiling_key_radius.h` | 3 430 | `afada4ae46bf3485043760dd0bd40bde` | **逐字相同** |

- **4 文件合计 275 235 B**（父包 273 789 B，+1 446 B），预算 `< 399 360 B` ⇒ 余量 **124 125 B**。
- CRLF = **0**（`op_kernel/radius.cpp` 按 `\n` 写入，落盘后复查过 `\r\n` 计数为 0）。
- `workspace` 不变（`GetWorkspaceSizes(1)[0] = 0`，host 文件逐字未动）。
- 本包**未发炮**，无 sid。所有时间/收益一律 `[UNVERIFIED]`；`[VERIFIED]` 只用于本机语义门禁。
- **足迹**：仓里只新增两处 —— `ops/radius/v2074-c5-slab-c4-wb/`（本包）与 `build/v2074_gate/`（门禁，在
  `.gitignore` 内）。父包 `v2071-c6-c3-base` 4 文件 md5 复查**逐字未变**（249 706 / `f127c655…`），
  其它既有包与冻结区**零写入**；未执行任何 `git add/commit/reset/push`。

血统链（父包自述）：`v2058-t8-halo2d-ycast` → … → `v2067-c4c5-2x`（S5-A 失败并回滚）
→ `v2070-csr-part` → **`v2071-c6-c3-base`**（c6 走 2D 格 CSR + kW 写回）→ 本包。

---

### 1. 唯一变量：装池粒度（精确到行）

改的**只有** `RadiusGlobalCSR<DD,FP16>` 阶段 5"把邻域格里的点搬进 UB 池"这一处，三块代码：

#### 1.1 槽数组（v2074 L4053–4056，父包 L4053 一行）

```cpp
// 父包
int32_t sCell[27]; int32_t sCnt[27];
// 本包
int32_t sOff8[9]; int32_t sLen8[9];   // 段 = 池 GM 起点 / 段内点数
```

#### 1.2 邻域枚举：`dx` 内层循环 → 行段（v2074 L4071–4099 ← 父包 L4068–4089）

```cpp
// 父包：逐格入表（9 格 2D / 27 格 3D）
for (dz..) for (dy..) for (dx ∈ {-1,0,1}) {
    cc = x0 + y0*gx + z0*gxy;
    ccnt = u.cTot[cc];  if (ccnt <= 0) continue;
    sCell[nsl] = cc; sCnt[nsl] = ccnt; ++nsl;
    used += (ccnt + 7) & ~7;   real += ccnt;
}
// 本包：每 (dz,dy) 行一段
const int32_t xl = (cx > 0) ? (cx - 1) : 0;
const int32_t xh = ((cx + 1) < gx) ? (cx + 1) : (gx - 1);
for (dz..) for (dy..) {
    rowB = y0*gx + z0*gxy;
    sl = Σ_{x0∈[xl,xh]} u.cTot[x0 + rowB];       // 段内点数之和
    if (sl <= 0) continue;
    sOff8[nsl] = u.cOff[xl + rowB];  sLen8[nsl] = sl;  ++nsl;
    used += (sl + 7) & ~7;   real += sl;         // ← padding 从"逐格"变"逐段"
}
```

#### 1.3 装池循环（v2074 L4133–4145 ← 父包 L4133–4143）

```cpp
// 父包：每格 3 发（2D）/ 4 发（3D）
for (s < nsl) { ccnt = sCnt[s]; cstart = u.cOff[sCell[s]];
    DataCopyPad(u.ppx[wr], gSX[cstart], {1, ccnt*4, 0,0,0}, padF);   // + y / (z) / j
    wr += (ccnt + 7) & ~7; }
// 本包：每段 3 发（2D）/ 4 发（3D），长度 = 段内点数
for (s < nsl) { sl = sLen8[s]; cstart = sOff8[s];
    DataCopyPad(u.ppx[wr], gSX[cstart], {1, sl*4, 0,0,0}, padF);     // + y / (z) / j
    wr += (sl + 7) & ~7; }
```

口径要点（**四个"不"**）：
1. **不改装载字节数**：段内 N 格的实数区间就是 `[cOff[cc(xl)], +ΣcTot)`，一次拷 `sl*4` B，
   与"逐格拷 3 段"的并集**逐字节相同**（见 §2.1）。
2. **不改 pad 语义**：pad lane 仍由 L4122–4125 的整池 `Duplicate` 预先投毒（`ppx/ppy/ppz=1e30`、
   `ppj=-1`），段尾 `(sl+7)&~7` 只决定实数区之后**哪几条 lane 保留毒值**，不影响任何实数 lane。
3. **不改 `al` 的用法**：`al64 = (used+63)&~63` 仍是"池长"的唯一来源，`CompareScalar/GatherMask/
   RadiusSortPoolG/`as`` 全部照旧读它（只是数值变小了，见 §4）。
4. **不改写回**：`gO1/gO0/gCN` 三处写回一字未动（见 §5 —— 父任务里的"Opt 2 批写回"被读源推翻，没做）。

---

### 2. 正确性论证（逐条都可回查）

#### 2.1 `cOff` 是**全核密排**前缀 ⇒ 段内 GM 区间真的连续

- 调用点 L3868（父/子包相同）：
  `RadiusCsrPrefixVec<DD>(u, u.cAcc, u.hrow, u.cOff, u.cMy, u.cTot, C)`；
  其中 `u.cAcc` = **40 行直方图之和**（L3862 对 `r = 0..39` 全加），即**全局逐格总数**。
- `RadiusCsrPrefixVec`（L3574–3625）内部：`offT = 排他前缀(A - src)`（**不掺 `pre/hrow`**）、
  `myT = offT + hrow`。⇒ `cOff[c+1] == cOff[c] + cTot[c]` **严格成立**、池里**没有按格对齐的空洞**。
- Stage 4 写点用的正是 `dst = u.cMy[cid] + slot`（L4001），即"段起点 + 前面各核在该格的条数"，
  与 `cOff` 同一坐标系 ⇒ 池按 (z,y,x) 行主序**紧排**。
- 于是同一 `(z,y)` 行上 `x∈[xl,xh]` 的格 `cc(x)` 满足 `cOff[cc(x+1)] = cOff[cc(x)] + cTot[cc(x)]`，
  区间 `[cOff[cc(xl)], cOff[cc(xh)] + cTot[cc(xh)])` = 一条连续 GM 段，长度 = `Σ cTot`。
- **空格不破坏连续性**：`cTot = 0` 的格 `cOff` 不动，段长公式仍成立（父包跳过它，本包把它算成 0 长度，
  两者得到的实数集合相同）。

#### 2.2 段内顺序与父包不同，但**语义无关**

父包池序：格子按 `(dz,dy,dx)` 字典序、格内按 GM 序。本包池序：段按 `(dz,dy)`、段内按 GM 序。
池序只影响两件事，两件都做过论证：

1. **`spOK`（排池）路**：`RadiusSortPoolG<DD>`（L3404–3437）先算 key = `-j`（`Muls(ppj, -1)`，
   再把 `-1` 的 pad 压成 `-1e30`），`Sort32`+`MrgSort` **降序** ⇒ 实数按 `j` 升序、pad 全落到尾巴；
   随后 `Gather` 把 `ppx/ppy/ppz/ppj` **整池重排**。⇒ 输入池序被**完全置换掉**，输出与输入序无关。
   池内 `j` 值互不相同（每点只出现一次）⇒ 无并列、排序结果唯一确定。
2. **`!spOK` 路**：L4274 起的插入排序逐条比较 `j` 把命中按 `j` 升序插进行缓冲，与输入序无关。
3. **`qsArm`（逐查询 96-lane 小排序）路**：同理，按 `j` 键排序，与池序无关。

`GatherMask` 永远不会选中 pad：pad 的 `ppx/ppy/ppz = 1e30` ⇒ `d2 ≈ 1e60 >> r2`（`r2 = r*r ≤ ~4e2`），
`d2 ≤ r2` 恒 false；`a.ignSame` 的罚项读 `ppj = -1` 也只会把 pad 推到更后面。

#### 2.3 `al` 变小是**安全的**（不是"绕过门限"）

`used` 由逐格 `Σ(ccnt+7)&~7` 变成逐段 `Σ(sl+7)&~7 ≤ used_old`（每段最多省 2×7 lane；
3D 最多 9 段 ⇒ 省 ≤ 126 lane，2D 最多 3 段 ⇒ 省 ≤ 42 lane）。因此：

- `al64 = (used+63)&~63` 只会**变小或不变**；`real ≤ used ≤ al64` 不变 ⇒ 池一定装得下、
  `GatherMask` 的 `calCount = al` 一定覆盖全部实数。
- 变小可能让**边界格**从"装不下（`al64 > pcap`）⇒ 逐查询标量回退"变成"装得下 ⇒ 走向量批处理"。
  这两条路都是**语义正确**的（一条是空间哈希 + 排池/插入排序，另一条是 L4392 起的全量标量扫），
  逐位相同的责任由门禁的 `A == B` 承担（A 列 = 标量参考 `RadiusRunRange`，与池布局无关）。
- `spOK`/`qsArm` 的门限（`real>=64`、`al64<=nmax`、`qn<8`、`al64>=512`）会因 `al64` 变小而在**个别格**
  上换臂 —— 同样三条路等价，门禁覆盖。

---

### 3. 为什么这不是"已封方向"（v2067 的 S5-A 反向证据怎么被消解）

`v2067-c4c5-2x` §3.2 做过**同一想法**并回滚（18 例里 8 例 `A != B`，`mrgsort` 计数变化）。
那次失败的**真因**后来被它自己 §5.2 的二分定位到：`Cast(rw, hits, nc8)` 读了 `GatherMask` 未定义的尾巴
（`nc8` 而非 `cnt`），与"段"本身无关；而 `nc8` 这条尾巴在**父包 v2071 已被 L4285–4296 的"批尾一次
V→S + 逐条补 -1"兜住**（本包一字未改）。本包与 v2067 那版的三点差别：

| 项 | v2067 那版 | 本包 |
|---|---|---|
| padding 粒度 | 按格 / 试图按"段"但段构造与 `al` 未同步 | **只按段**，`used` 与 `al64` 由段长公式一次算出 |
| pad lane 初值 | 依赖上一轮残留 / 尾部未初始化 | **整池 `al` 先 `Duplicate` 投毒**（父包既有） |
| 行缓冲尾巴 | `Cast(..., nc8)` 读未定义 | 父包已改"批尾统一补 `-1`"，本包不动 |

⇒ 若本包门禁仍出现 `A != B`，**第一嫌疑**依次是：(a) 段区间算错（`cOff` 密排前提被别处破坏）、
(b) `DataCopyPad` 的 `blockLen` 语义（非 32 B 倍数是否真按字节落地）、(c) `al64` 换臂暴露了
`!spOK` 路的另一个潜在越界。NOTES 结尾的"盲点"一节列了本地门禁查不出来的部分。

---

### 4. DMA 账（静态计数，可由代码逐行复核）

设一格邻域里非空格数 `Nc`、非空行段数 `Nr`（`Nr ≤ 9` 且 `Nc ≤ 3·Nr`）：

| 形状 | 父包 装池 DMA / 格 | 本包 | 最密时 | 最稀时 |
|---|---|---|---|---|
| 2D（DD=2，3 平面 x/y/j） | `3·Nc ≤ 27` | `3·Nr ≤ 9` | 27 → **9**（3.0×） | 3 → 3（1.0×，只有 1 个非空格） |
| 3D（DD=3，4 平面 x/y/z/j） | `4·Nc ≤ 108` | `4·Nr ≤ 36` | 108 → **36**（3.0×） | 4 → 4 |

- 每发字节数从 `ccnt*4`（c5 实测账 ≈246 B/发）变成 `sl*4`（≈3×≈730 B/发），**总字节数不变**
  ⇒ 省掉的是 MTE2 的**发射扇出**（每发一条指令 + 一次 UB 写地址推进），不是带宽。
- 判题 c4/c5 是**稠密档**（`h ≈ 37 点/格`、`k = 64`；`n` 分箱 c4 `[16384,24576)`、c5 `[57344,65536)`）
  ⇒ 每格邻域 9 / 27 个格**几乎全非空**，`Nc → 3·Nr` 的上界基本取到 ⇒ 上表"最密"列就是判题读数。
- 稀疏 `r` 档（`r=0.1/0.126` 的本地用例）里 `Nc` 小，收益按 `Nc/Nr` 线性退化，最坏 1.0×
  ⇒ 本机制**只对稠密档有量级收益**，这与 `v2067` §1.2 把 ④ 记为 `c5` 的 62 %、`c4` 的 20 % 一致。
- 修订：`v2067` NOTES 表里 2D 写成"9 格 × 4 平面 = 36 发"、§6 写"36→12"，
  实测代码 2D **只装 3 个平面**（`ppz` 在 `if (DD == 3)` 里，v2067 L4249 / 本包 L4140）
  ⇒ 2D 的正确读数是 **27 → 9**（不是 36 → 12）。

---

### 5. 父任务里的"Opt 2：批写回"为什么**没做**（前提被读源推翻，不是省事）

父任务设想：批内 `qi = qbase + tq` 连续，于是 `cnt` 与 `o1` 行可以各合成一次 `DataCopyPad`。
**这个前提不成立**：

1. **`qi` 是全局查询号、且稀疏。** Stage 4 写查询池：`pQJ[dst] = (float)(int32_t)(st + t)`
   （L4033），`dst = qMy[cid] + slot`（L4029）；Stage 5 读回 `qi = u.qif.GetValue(q + tq)`
   （L4318）⇒ `qif` 里装的是**全局查询号**，按 `j` 升序但在同一格里**不连续**（查询是空间随机分布的，
   判题形状每格 ≈22 条查询）。而 `qbase = u.qOff.GetValue(c) + qp`（L4151）是**池内偏移**，
   两者不是同一个坐标系。⇒ `gO1[qi*kk]` 的这批目的地是**散点**，
   `DataCopyPad(gO1[qbase*kk], outBuf, nb*kk*8)` 会写到完全错误的行；同理 `gCN[qbase]` 也不是
   `pCN[qi]` 的连续版本。
2. **3D（c5）这一半本来就没有靶子。** `as = (al + 255) & ~255 ≥ 1792`（`al64 ≥ 64` 起）
   > `pcap/2 = 1024` ⇒ `TbB = min(4, pcap/as) = 1` ⇒ c5 的 `nb` **恒为 1**，"批内合并"无从谈起。
   2D 的 `nb` 常态是 2（`as=256..2048` ⇒ `TbB=2..4`），最多把每批 2~4 发变成 2 发。
3. 因此把写回也合并**必须换存储布局**（池改成"查询连续"、`out0/out1` 的行序意义重排），
   那会同时改 Stage 4/5/6 的语义与 `out0` 的 `qi` 填充逻辑 —— 属于**另一个变体**，不在本包。
   ⇒ 本包严格执行"一个变体只改一件事"，写回一字未动。

> 顺带记录（对下一刀有用）：`pCN[qi] = (float)cnt` 是**每查询一次标量 GM 存**（L4294 附近，2D `nb` 批内
> 逐条发）。按 `AGENTS.md` §0.7 的 73 cycle/标量 GM 存取，c4 每核 ≈557 条查询 ⇒ ≈4.1e4 cycle ≈ **c4 的 9 %**
> 量级；但按 `FACTS.md` §23 ④ 的判题机口径（每命中 2 次标量存只值 39.3 cycle/查询），它**不是瓶颈**。
> 两条口径矛盾 ⇒ 本包不碰它，且不下结论。

---

### 6. 本地门禁证据

#### 6.1 静态体检（发炮前）

```
python -X utf8 -B build/_prefire_check.py ops/radius/v2074-c5-slab-c4-wb
python -X utf8 -B build/_prefire_check.py --parent=ops/radius/v2058-t8-halo2d-ycast ops/radius/v2074-c5-slab-c4-wb
```

（实测见 §6.4）

#### 6.2 30 例 40 线程真同步 A/B 门禁

```
python -X utf8 -B build/v2074_gate/gate_v2074_csr.py
```

门禁由 `build/v2074_gate/make_gate.py` 从 `build/v2071_gate/gate_v2071_csr.py` 改 3 个锚点（包名 / 输出目录）
生成，**用例矩阵 30 条、PROBE 11 槽、T9 光环翻转断言一字未改**（唯一变量原则）。
断言口径：A 列 = 标量参考（`RadiusRunRange`，`bn=1`，无 `RADIUS_HAVE_VEC`）为金标准，
B 列 = 40 线程跑 `RadiusGlobalCSR`（`bn=40`）；**逐字节相同**、`ok=40/40`、`nqsum==m`、
`unwritten0/1 == 0`、`viol == 0`、kW 8 例 `pfx=80`、fail-closed 4 例 `pfx=0`、T9 光环探针 id5 全 0。

（实测见 §6.4）

#### 6.3 机制真执行证据（不能只看"全绿"）

`AGENTS.md` §9-⑳：门禁全跑 `bn=1` 的分支对"每核工作量/并行度"零覆盖；本包改动在**每核都跑**的阶段 5
主循环里，故 `ok=40/40` 本身就是"40 核都进过装池循环"。另外用 PROBE 直方图对比父包/本包：

- `used`（池长，`used += (sl+7)&~7` 的累积值）必须**逐档不变或变小**，且 `pb[2]`（`spOK` 次数）
  与 `pb[1]`（`!spOK` 次数）之和 > 0；
- `pfx` 仍恒 80（`RadiusCsrPrefixVec` 40 核 × 2 次）⇒ 段 3/4/5 的坐标系没被本包破坏。

（实测见 §6.4）

#### 6.4 实测输出（2026-11-30 本机跑，全绿）

**① 静态体检**

```
$ python -X utf8 -B build/_prefire_check.py ops/radius/v2074-c5-slab-c4-wb
[WARN] v2074-c5-slab-c4-wb  (0 err / 0 warn)  ← 无 --parent，只体检
RESULT: PASS

$ python -X utf8 -B build/_prefire_check.py --parent=ops/radius/v2058-t8-halo2d-ycast \
      ops/radius/v2074-c5-slab-c4-wb
差分：新增/改动 421 行（父包 v2058-t8-halo2d-ycast）
[WARN] v2074-c5-slab-c4-wb  (0 err / 14 warn)
        W B2 L1614/L1615 V_S(0) ; L4362..L4537 V_MTE3(0)/MTE3_V(0)   ← 全部继承自 v2071 血统，非本包新增
RESULT: PASS（可发）
```

14 条 `B2` 是**父包 v2071 就有的 flag 编号提示**（同一编号在互斥依赖域里复用，v2071 的门禁已按此口径通过），
本包**没有新增任何 `SetFlag/WaitFlag`**；4 类致命形态（`A1` 变长 `blockLen` / `A2` 非 8 倍数 /
`A3` UB 基址非 32 B 对齐 / `A4` 位图步长）**全 0**。

**② 30 例 40 线程真同步 A/B**

```
$ python -X utf8 -B build/v2074_gate/gate_v2074_csr.py
[0/3] PREFIX UNIT: 160 组（C/DD/分布/UB 预填）bad=0  -> PASS
[1/3] prefire check  -> PASS
[2/3] 编译 OK: A.exe / 编译 OK: B.exe
      ... 30 个用例逐条 A==B: True  ok=40/40 ...
RESULT: PASS   (30 个用例：40 线程真同步 A/B 逐字节相同 + 全 ok + 光环关闭(T9) + cid 缓存双向 + 向量前缀和 40/40)
GATE PASSED ON v2074-c5-slab-c4-wb!
```

- **30/30 用例 `A == B: True`（逐字节相同）**，`ok=40/40`、`nqsum == m`、`unwritten0/1 = 0`、`viol = 0` 全部保持。
- `pfx`（探针 id10，每核 2 次 `RadiusCsrPrefixVec`）：**20 例 80，10 例 0** —— 与父包**逐例相同**
  ⇒ 段 3/4/5 的坐标系与"哪些格 fail-closed"完全没变。
- `kW` 8 例全部 `pfx=80` 且 `A==B`（`rst=16/24/32` 三档 × 三密度）；fail-closed 4 例
  （`kW-k7/k9/k25-nofit`、`kW-k31-dense-r2`、`k2048-d3-degrade`、`degenerate-bigr`、`r0-allminus`）全部 `ok=0/40`、`pfx=0`。
- T9 光环（本包 `haloG=false` 未动）探针 id5：`c4-real / c4-ign / c4-pool / c4-r005 / c4-gp1360` **全 0**。

**③ 机制真执行的证据（关键：不只看"全绿"）**

排池路的"排池长度"就是 `al = al64 = (used+63)&~63`，`used` 变小 ⇒ ① `MrgSort` 的合并轮数变少
（`mrgsort` 计数下降），② `Sort32` 次数（= 排池次数，与长度无关）**不变**。实测正是这个形状：

| 用例 | `Sort32` 次（= 排池次数） | `MrgSort` 次 | 解读 |
|---|---|---|---|
| `halo-c4-real` (c4 判题形状) | 376 → **376**（±0） | 2735 → **2683**（−52） | 排池的格一个没少，池变短 |
| `halo-c4-r005-d2` | 1117 → **1117**（±0） | 3552 → **3439**（−113） | 同上（稀疏档） |
| `halo-c4-gp1360` | 1136 → **1136**（±0） | 3592 → **3462**（−130） | 同上 |
| `halo-c4-ign-d2` | 316 → **316**（±0） | 2305 → **2277**（−28） | 同上 |
| `c5-d3-f32-n61k` (c5 判题形状) | 4308 → **4308**（±0） | 7444 → **7342**（−102） | 3D 池同样变短 |
| `c5-d3-f16-n61k` | 4188 → **4187**（−1） | 7670 → **7526**（−144） | 同上 |
| `d3-k128` | 799 → **799**（±0） | 3401 → **3132**（−269） | 3D 大池收益最大 |
| `kW-k25-n4k-m16k` | 466 → **466**（±0） | 1082 → **936**（−146） | kW 档同样受益 |
| `nofit-n20k-m2k` | 275 → **284**（+9） | 1746 → **1763**（+17） | 唯一反向：`al64` 变小后 9 个格**新挤进** `spOK` 路 |

`used` 直方图（探针 id1/id2 的 24 槽直方图，槽宽 64 lane）也整体左移，例如：

```
halo-c4-real   old used(spOK)=256:3 320:1 448:43 512:13 640:3  704:109 768:84
               new used(spOK)=256:3 320:1 384:4  448:44 512:8  640:15  704:150 768:31
d3-k128        old used(spOK)=64:12 128:81 192:205 256:168 320:133
               new used(spOK)=64:43 128:223 192:190 256:143            ← 众数 320 → 128
halo-c4-r005   old used(spOK)=64:8  128:155 192:832 256:2
               new used(spOK)=64:39 128:493 192:465                   ← 众数 192 → 128
```

⇒ **机制确实执行了**（每格池长下降、排池次数不变、合并轮数下降），而**输出逐字节不变**。
这与 §2 的正确性论证方向一致：变的只是"pad lane 落在哪里"，实数集合与 `j` 序一字未改。

**④ 复现命令与产物**

- 门禁脚本：`build/v2074_gate/gate_v2074_csr.py`（由 `build/v2074_gate/make_gate.py` 生成）
- 生成出的对拍驱动：`build/v2074_gate/_run_matrix.py`（30 000+ B，与 `build/v2071_gate/_run_matrix.py` 逐字相同）
- 输出目录：`build/v2074_gate/_out/`（`A.exe` / `B.exe` / 逐例 byte 结果）
- 日志：`build/v2074_gate/log_v2074_gate.txt`（PowerShell `Tee-Object` 产出，**UTF-16LE**；
  UTF-8 副本 `log_v2074_gate_utf8.txt`）

#### 6.5 `_suite_vec.py`（29 用例语义套件）在本血统上**编不过——父包同样编不过，非本包引入**

```
$ python -X utf8 -B build/_suite_vec.py v2074-c5-slab-c4-wb
== 套件：v2074-c5-slab-c4-wb   (29 个用例 × 2 列) ==
  编译 OK: v2074-c5-slab-c4-wb_A.exe        ← A 列（标量参考）能编、能跑
  编译失败: v2074-c5-slab-c4-wb B           ← B 列（RadiusGlobalCSR）编不过
```

用 `build/v2074_gate/probe_suite_vec.py` 把编译错误按"缺哪个 API"分类，**父子两包逐类计数完全相同**：

| 缺失项 | `v2074`（本包） | `v2071`（父包） |
|---|---|---|
| `'MrgSortSrcList' was not declared` | 5 | 5 |
| `'MrgSort' was not declared` | 5 | 5 |
| `'Sort32' was not declared` | 4 | 4 |
| `no matching function for call to 'Cast'` | 4 | 4 |
| 其它（级联） | 11 | 11 |

⇒ 根因是**冻结的** `build/research/2dtile/shim2dt.h` 只实现了三个伪 API（L313–411），**没有 `Sort32` /
`MrgSort` / `MrgSortSrcList` 桩，也没有 `Cast(float ← int32)` 重载**，于是 `RadiusGlobalCSR` 的 3D 特化
根本进不了编译。**父包 v2071 是同一个形状**（同一份固件、同样的 5/5/4/4/11）⇒ 这是血统既有的盲点，
不是本包引入的缺陷；本包对它**零贡献也零恶化**。

**所以本包的语义门禁只能、也确实由 §6.2 的 40 线程 A/B 承担**（更强：30 个真执行用例 × 40 核 × 逐字节，
而不是 29 个单线程 stub 用例）。这一条必须在交接里说清，避免下游把"`_suite_vec` 红"误读成"本包有问题"。

#### 6.6 `check_scope.py --check` 在本仓**基线已过期**，其判定对本包无意义

```
$ python -X utf8 -B handoff/gpt/tools/check_scope.py --check
  基线时间 : 2026-11-23T21:49:26+0800
  HEAD     : 6355060eb4 (动了，见下)
  [FAIL] 分支变了：overnight/radius-overnight-1121 -> main
  [FAIL] 受控文件被改：2_roxy/TRANSCRIPT.md / AGENTS.md / README.md / build/cell_diff/* (…4326 条越界)
  handoff/gpt 内改动 : 73735
  RESULT: FAIL
```

该脚本拿的是 **11-23 的基线 + 另一条分支**（`overnight/radius-overnight-1121`），而当前仓在 `main` 上、
`build/` 下已积累 **7 万余个**别的会话留下的产物 ⇒ **它现在对任何包都返回 FAIL**，与"谁改了什么"无关。
本包**无法也不该**修它（修它需要动 git 索引，属禁令）；能自证的是 §0 的足迹一条：
`git status --porcelain -- ops/radius/v2074-c5-slab-c4-wb` 只有一行 `?? ops/radius/v2074-c5-slab-c4-wb/`（新包），
`ops/radius/v2071-c6-c3-base` 的 4 个 md5 与接手时逐字相同。

---

### 7. 预期增益与预登记判据（`[UNVERIFIED]` —— 本机无 NPU）

**预期（`[UNVERIFIED]`）**：
- `c5`（3D，装池 108 → 36 发/格，④ 占 body ≈62 %）：若 ④ 的价里有 1/2 是发射扇出，则 `c5` 可望
  **−20 % ~ −40 %**；保守下界按"④ −1/3、④ 占 62 %"⇒ `c5` **−20 %**。
- `c4`（2D，27 → 9 发/格，④ 占 body ≈20 %）：可望 **−5 % ~ −13 %**，保守下界 **−5 %**。
- `c1/c2/c3/c6/c7/c8`：`RadiusGlobalCSR` 的门（`a.bn==40`、`!a.seg`、`n≥4096`、`m≥1024`）只对
  c3/c4/c5 成立（`v2071` 自述），其余格不进口本改动 ⇒ 预期 **0**（代码体积 +1 446 B 的梗税按
  `AGENTS.md` §0.5-2 的 0.005 µs/KB ≈ 0.007 µs，可忽略）。

**预登记判据（发炮后按判题机逐格 µs 判，不看分数）**：
1. `c5` 相对同夜重交的父包 `v2071` **≥ 5 % 变快**（`t_c5 / t_c5(v2071) ≤ 0.95`）才算机制兑现；
2. `c4` **≥ 3 % 变快**；
3. `c1/c2/c6/c7/c8` 任一格变慢 > 0.5 µs ⇒ 视为体积/布局副作用，回滚；
4. 8/8 Pass，任一格 WA/RE ⇒ 直接回滚（不看 c5 收益）。

**反证条件（提前写好，免得事后找理由）**：若 `c5` 只降 < 5 %，说明 ④ 的价不在"发射扇出"而在
"每发都要一次的 UB 目标地址推进 / MTE2 队列深度"，本机制判**无效**，S5-A 这一族应整体关闭，
下一刀转 `cB/cE` 加权切分（`v2067` §6 第 2 条）。

---

### 8. 本地门禁**查不出来**的东西（必读，别把"全绿"当"真机不炸"）

1. **`DataCopyPad` 的 `blockLen` 非 32 B 倍数**：父包已经在用 `ccnt*4`（任意字节数），本包只是把它变成
   3 倍大（最多 ≈16 KB/发）。本地 shim 只做逐元素拷贝，**完全不知道 32 B 写粒度规则**。
   ⇒ 真机风险点只有一个：`sl*4` 超过单发上限（若存在，通常是 2^16-1 B ≈ 8 192 点/lane ⇒ 本包
   段长上界 `pcap = 4096` 点 = 16 384 B **可能触线**）。**这是本包唯一的新增真机风险**，已在
   §4 记明；若判题机 Q1 直接 RE，第一嫌疑就是它，补救方案 = 把 `sl` 按 2048 点切成 2 发（2D/3D 同）。
2. **UB 对齐**：`wr` 恒为 8 的倍数（段尾 `(sl+7)&~7`），`u.ppx[wr]` 的基址 = `oPX + wr*4` ≡ 0 (mod 32)。
   本地 shim 不检查，真机可能因别处布局改动而错位 —— 但本包**没动 `RadiusCsrUB` 任何偏移**
   （12 条 `static_assert` 原封不动，门禁 `[0/3]` 步骤逐条复核）。
3. **`al` 变小引起的"换臂"**：本地用例覆盖 30 条（含 3D/2D、多密度、kW、fail-closed、fail-open），
   但判题 8 格的 `n/m/k/r` 只部分重合；某格若因 `al64` 跨过 `nmax=1024/2048` 而**首次**走 `spOK`，
   本地未必有同形态用例 ⇒ 该臂的真机行为属**新增覆盖**
   （缓解：`spOK` 路在父包里已被本地大量用例覆盖，`al64` 只决定"多走/少走"，不新增代码路径）。
4. **`_suite_vec.py`（29 用例）在本血统上编不过**：冻结的 `build/research/2dtile/shim2dt.h` 缺
   `Sort32/MrgSort/MrgSortSrcList` 桩与 `Cast(float←int32)` 重载（§6.5 给了父子逐类计数：5/5/4/4/11 全同）
   ⇒ 3D 特化进不了编译。**本包的检验力来自 40 线程 A/B（30 例 × 40 核 × 逐字节），不来自 `_suite_vec`。**
   告警：**别把"`_suite_vec` 红"读成"本包有问题"**——父包 v2071 同样红，且红法一模一样。
5. **性能**：本机无 NPU/CANN，`_devlab.py ping` 恒坏 ⇒ §7 的百分比全是模型账，**不许当实测引用**。

---

### 9. 下一步（不在本包范围）

1. **`sl` 单发上限**：若真机实测 RE，按 §8-1 切成 `≤2048` 点/发（段数翻倍仍然远少于逐格）。
2. **`as` 从 256 lane 粒度降到 64**：`as = (al+63)&~63` 会让 `TbB` 更容易填满 4（每批覆盖查询数 ×2），
   与装池扇出正交，可另立一包。
3. **装池与查询批处理重叠**（MTE2 预取下一段同时算上一段）：依赖 `SetFlag/WaitFlag<MTE2_V>` 双缓冲，
   属于流水改造，须单独论证 UB 预算。
4. **`cB/cE` 加权切分**（`v2067` §6 第 2 条）：本包让"每格装池价"下降但**没动每核格数不均**，
   两者正交。
