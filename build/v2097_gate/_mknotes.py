# -*- coding: utf-8 -*-
"""生成 ops/radius/v2097-csr-batch-s5-fuse-o0/NOTES.md（LF，无控制字符）。"""
import io
import os
import re

ROOT = r"D:\cann_gcc_2026_mfg"
DST = os.path.join(ROOT, "ops", "radius", "v2097-csr-batch-s5-fuse-o0", "NOTES.md")

T = r'''# v2097-csr-batch-s5-fuse-o0 —— Stage-5 `!spOK` 路的查询批处理（Lever B）

`sid: 未发`

| 项 | 值 |
|---|---|
| 血统包 | `ops/radius/v2091-f1-qbt-csr` |
| 父包 kernel md5 | `e376690a41056825b7188be85f9c7a46`（252 889 B） |
| 本包 kernel md5 | `d7832968c319d0ea4439ecfc82a4d9a6`（254 420 B） |
| 唯一变量 | `op_kernel/radius.cpp`：L4258–4292 + L4305 + L4317 + L4296 + L4320（`!spOK` 分支批处理） |
| kernel diff | 3 个 hunk，`+26 / -9` 行，**全部**落在 `!spOK` 那一段内 |
| 其它 3 文件 | 与父包**逐字节相同**（`op_host/radius.cpp` md5 `44e286f74326`、`radius_tiling.h` `1036a1500402`、`tiling_key_radius.h` `afada4ae46bf`） |
| UB 峰值 | **未变**：`RadiusCsrUB<2>::ubEnd == 188 928 B`、`<3>::ubEnd == 172 032 B`（预算 192 512 B）⇒ 未新增任何 tensor |
| workspace | `GetWorkspaceSizes(1)[0] = 0`（host 逐字节继承父包，未改） |
| 代码体量 | 4 文件均 < 399 360 B（kernel 254 420 B） |

---

## 1. 唯一变量：`!spOK` 分支的 `GatherMask` 批处理

### 1.1 父包已经做了什么、还剩什么（**先核实再改**）

父包 `v2091-f1-qbt-csr` 的 Stage-5 有两条路：

| 路 | 位置（父包行号） | 状态 |
|---|---|---|
| `spOK`（整池已排好） | L4116–4256 | **已经是 QBT**：批内 `nb` 条查询的 `GatherMask` 一次发完（落点 `u.dd[tq*as]`）+ **一次** `PipeBarrier<PIPE_ALL>` ⇒ 每批一次 V→S |
| `!spOK`（`qsArm` 96-lane 小排序 / 纯标量插入） | L4257–4339 | **仍是逐查询**：`for (tq...) { GatherMask(u.hits, ...); PipeBarrier<PIPE_ALL>(); ... }` ⇒ **每条查询一次 V→S 地板** |

⇒ 父包消除的是 `spOK` 路的每查询 V→S；`!spOK` 路的**每查询 `PIPE_ALL` + 每查询 `hits` 落点复用**原封不动地留着。

### 1.2 本条路径不是稀有分支（门禁探针，`bn = 40`，34 例）

`nosok`（探针 1 = `!spOK` 格个数，40 核求和）在 27 个真进 CSR 的用例里 **26 个 > 0**，大头顶部：

| 用例 | `nosok` | `fus`（本包探针 14 = 真跑过的 `!spOK` 批数） |
|---|---|---|
| `c5-d3-f32-n61k` | 892 | 3 722 |
| `c5-d3-f16-n61k` | 864 | 3 538 |
| `nofit-cid-d2` | 653 | 725 |
| `nofit-cid-d3` | 427 | 1 833 |
| `kW-k31-hot` | 295 | 2 784 |
| `d3-k128` | 283 | 283 |
| `qcell-dom-d3` | 265 | 311 |
| `halo-c4-k512-d2` | 88 | 3 534 |
| `halo-c4-real` | 4 | 6 |

（完整 27 行见门禁输出 `Lever B 执行证据` 那一行。）

### 1.3 改法（与 `spOK` 路**同构**）

```cpp
} else {
    Duplicate(u.dd, -1.0f, (uint32_t)w);            // 预填：Cast 后尾槽天然 -1
    PipeBarrier<PIPE_V>();
    LocalTensor<int32_t> ddI = u.dd.ReinterpretCast<int32_t>();
    uint64_t nhv[16];                               // nb <= TbB <= 16
    for (int32_t tq = 0; tq < nb; ++tq) {
        GatherMask(ddI[tq*as], u.ppj.ReinterpretCast<int32_t>(),
                   u.msk.ReinterpretCast<uint32_t>()[(tq*as)/32], true, al, {1,1,0,0}, nhv[tq]);
        if (tq + 1 < nb) { PipeBarrier<PIPE_V>(); }
    }
    PipeBarrier<PIPE_ALL>();                        // 整个批**一次** V→S：nhv[] 全部可见
    for (int32_t tq = 0; tq < nb; ++tq) { ... hitT = ddI[tq*as]; nhx = nhv[tq]; ... }
}
```

**逐字节等价论证（逐条）**

1. **落点合法**：`u.dd` 有 `pcap` lane（DD2 4096 / DD3 2048），`nb*as = w <= pcap`（`TbB = pcap/as` 且 `<= 16`），
   槽宽 `as >= al` ⇒ 单次 `GatherMask` 写 `[tq*as, tq*as+al)` 不越槽、批内不互相覆盖。
2. **`u.dd` 此刻已死**：本轮它是 `dB`（`LocalTensor<float> dB = u.dd;`），最后一次读是 `CompareScalar(u.msk, dB, a.r2, ...)`；
   下一轮批头 `for (d...) Adds(dB[ts*as], src, -y, al)` + `Mul(...)` + `Add(...)` 覆盖 `[0, w)` 全部槽 ⇒ 无脏值残留。
3. **尾槽语义不变**：`-1.0f` 预填后，`Cast` 是**数值转换**（`-1.0f → -1`），与 `spOK` 路逐字节同源；
   标量 / `qsArm` 路只读 `[0, nhx)`，不读尾槽。
4. **命中取值不变**：`GatherMask` 的源（`u.ppj`）、掩码切片（`u.msk[(tq*as)/32]`）、`al`
   与父包逐字节相同；父包落点是 `u.hits`，本包是 `ddI[tq*as]`，两者元素类型（`int32_t`）与内容（float 单值的位型）完全一致 ⇒
   `RadiusBitsToFloat((uint32_t)hitT.GetValue(t))` 与父包 `u.hits.GetValue(t)` 等价，`hitT.ReinterpretCast<float>()` 同理。
5. **不动结构**：`o1` 行写、`pCN`、Stage-6、`syncAll #1–#5`/`#6`、`qa` 分区一律未改 ⇒ 跨核语义零变化。
6. **批循环外的状态**：`ddI`/`nhv` 声明在 `} else {` 块内（每批重入），不与 `spOK` 分支的同名量冲突。

---

## 2. Lever A：**实测证伪，已整段回退**（负结果，写清证据）

### 2.1 `pCN` / `gCN` **不能**搬进 UB（硬证，推翻"每核独立 cnt 槽"这个前提）

- `pQJ[dst] = st + t`（L4082，Stage-3 建表）：`dst = qMy[cid] + slot` 是**格主序**落点，`st + t` 是**查询自然号**。
- Stage 5 按**格主序**分槽（40 核按查询数均衡，`Q0i = m*bid/40`），每条查询用 `qi = u.qif[...]` = **自然号**：
  `pCN[qi] = cnt`；`gO1[qi*kk]` 写命中行。
- Stage 6 按**行号（= 自然号）**分段：`DataCopyPad(u.dd, gCN[q0], nq*4)`、`gO0[(q0+tb)*kk]`。
- ⇒ **一个核处理的查询自然号散落在 `[0, m)`**，不是核内相对下标。实测（`halo-c4-real`，m=22272，bid=5/26）：
  `slot=2784 → qi=8269`、`slot=14476 → qi=18258`；按"`qi - q0`"索引的 UB 槽实测越界到 `3680 / 3942 / 5485`。
- 结论：`cnt` 数组是**跨核共享**（每槽恰好被一核写一次、被另一核按行号读），
  任何"每核 `nq` 容量（`<= ceil(131072/40) = 3277`）的 UB 缓冲"都必然越界 ⇒ **Lever A 的 `pCN` 消除不可实现**。
  该段（`cntA/cntB` 张量、`RadiusCsrCntPut/Get`、`cCntUB` 门、Stage-6 缩行）**已全部删除**，
  现在 kernel 的 `pCN`/`gCN` 通路与父包逐字节相同。

### 2.2 融合写 `out0` + 删 Stage 6：**不安全**

- `o0` 输出缓冲**同时**是 GM scratch 的基址（`b0 = args_.o0`，`oTot ≈ 0.95 MB`@c4）：
  `pQJ/pCN/pSX/...` 全部落在 `o0` 的 `[0, oTot)` 里，Stage-5 全程被 40 核读写 ⇒ **删 `syncAll #4` / 删 Stage 6 都会破语义**。
- 唯一 race-free 的子集：`rowSafe = ceil(oTot / (kk8*8))` 只由 `(m, k, 布局)` 决定 ⇒ 40 核同值；
  行 `qi >= rowSafe` 的字节区间 `[qi*kk8*8, ...) >= oTot`，与 live scratch **可证不相交**，且每行只被一核写一次。
- 但它的收益 ≈ 0：只是把 Stage-6 的行构造（`Duplicate` + `-1` 补 + `Cast` + `DataCopyPad`）搬到 Stage-5，
  **op 数与 DMA 数完全相同**，Stage-6 本来就 40 核并行；多出来的 UB 槽与第二条写通路只增加风险。
- ⇒ 按"100 % race-free 才做"的要求，**不发**。（若日后要发，只允许 `!kW`、只写 `qi >= rowSafe` 的行，且 Stage-6 只补前缀。）

### 2.3 `syncAll #5` **不冗余**（父包必须保留）

`#5` 的位置：`DataCopyPad(u.dd, gCN[q0], ...)` 之后、写 `gO0` 行之前。
它保证"40 核都把自己的 `cnt` 读进 UB"**先于**"任何核覆写 `o0` 行"——而 `gCN` 正是 `o0` 缓冲里的 `[cnOff, cnOff+qStep)`。
删掉 `#5` ⇒ 某核可能在邻居读 `gCN` 之前就把那一段写成 `out0` 行 ⇒ 读到 `-1`/`qi` 值（数据竞争）。
（`#6` 是 kW 专属，父包已在 `#5` 之后，保持不动。）

---

## 3. Lever C（`cs = r/2` / 更细网格 / 抬 `pcap` / 抬 `TbB`）：**不可行**

- `pcap` = 4096（DD2）/ 2048（DD3）；`TbB = min(16, pcap/as)`，`as = (al + 255) & ~255 >= 256`。
- 抬 `TbB` 到 24/32 需 `pcap ≈ 8K`：`ppx/ppy/ppz/ppj/dd/tmp/ht` 各 `pcap` float ⇒ **+16~28 KB UB**，
  而 DD2 现峰 188 928 B、预算 192 512 B ⇒ **超预算**（会让 `RadiusCsrUB<2>` 的 `static_assert` 直接不过）。
- `cs = r/2`（半格）只是把每格候选减半、格数翻倍：`as` 仍被 256 对齐地板卡住（`al < 256` 时 `as` 恒 256），
  批宽不变；而格数翻倍 ⇒ `cOff/cMy/cTot` 与 Stage-4 计数工作量翻倍、`ccap=1280` 也要翻 ⇒ **净负**。不发。

---

## 4. UB 图（与父包逐字节相同）

| 区块 | DD2 偏移 (B) | DD3 偏移 (B) | 大小 | 用途 |
|---|---|---|---|---|
| 9 × `ccap` 表（`cOff/cMy/cTot/qOff/qMy/qTot/cAcc/qAcc/hrow`） | 0 … 46 080 | 0 … 36 864 | `9*ccap*4` = 46 080 / 36 864 | 格前缀、计数、命中暂存 |
| `ppx/ppy/ppz/ppj` | 46 080 / 62 464 / 78 848 / 95 232 | 36 864 / 45 056 / 53 248 / 61 440 | 各 `pcap*4` = 16 384 / 8 192 | 伪池（坐标 + 点号） |
| `dd`（本包：批内 `GatherMask` 落点，**复用**） | 111 616 | 69 632 | `pcap*4` | 距离累积 → 命中暂存 |
| `tmp` | 128 000 | 77 824 | `pcap*4` | 临时 |
| `msk` | 144 384 | 86 016 | 512 | `CompareScalar` 掩码 |
| `ht` | 144 896 | 86 528 | `pcap*4` | 半精度/中间 |
| `qc/qi` | 161 280 / 162 816 | 94 720 / 96 256 | 1 536 / 512 | 查询坐标缓存 |
| `rw` | 163 328 | 96 768 | 6 144 | 行宽缓冲（3×512 float） |
| `hv` | 169 472 | 102 912 | 3 072 | 行宽半精度 |
| `row32` | 172 544 | 105 984 | 8 192 | 命中行（2048 × int32） |
| `sramp/off8/spA/spB`（DD2 复用死区：5 120 / 20 480 / 180 736 / 30 720） | … 188 928 | 114 176 / 122 368 / 139 264 / 155 648 | 各 16 384 | 排序斜坡 / 排序数据 |
| **`ubEnd`** | **188 928** | **172 032** | | `static_assert(== 188928)` L3288、`<= 192512` L3290、`<= 188*1024` L3291 |

本包**未新增任何 tensor**（Lever A 的 `cntA/cntB` 已删除）⇒ 三个 `static_assert` 与父包逐字节相同。

---

## 5. 门禁（全部本地、`bn = 40` 真同步）

命令：

```
python -X utf8 -B build/v2097_gate/gate_v2097_csr.py
```

- `[0/3]` `RadiusCsrPrefixVec` 单元测试 **PASS**
- `[1/3]` `build/_prefire_check.py --parent=ops/radius/v2091-f1-qbt-csr ops/radius/v2097-csr-batch-s5-fuse-o0`
  ⇒ **`RESULT: PASS（可发）`，0 error**
- `[2/3]` 34 用例 × 40 线程真同步 A/B 逐字节 ⇒ **`RESULT: PASS`，34/34**：
  每个 CSR 用例 `ok=40/40`、`nqsum = m`、`unw=0/0`、`viol=0`、`A==B: True`；
  非 CSR 用例 `ok=0/40`（父包同款退化档），`A==B: True`。
- **机制执行证据（探针 14）**：27 个真进 CSR 的用例中 **26 例 `nosok > 0` 且 `fus > 0`**，
  1 例（`halo-c4-pool-d2`）`nosok == 0` 且 `fus == 0` —— 双向一致，新分支不是死代码。
- **v2091 回归**：`nb >= 8` 批次命中 **10/10** 指定用例，`nbmax <= 16` 全部成立（QBT 门未被改坏）。
- 排序计数：`sort32 = 410`（`halo-c4-real`）、`mrgsort = 3019`，`viol = 0`（`CompareScalar` 计数恒 64 倍数）。

> 本地无 NPU/CANN ⇒ **没有任何实测 µs**；下表只有结构性预期。

---

## 6. 预登记判据（先写判据，后发炮）

- **P1（机制成立）**：判题逐格 µs，`c4` 或 `c5` 相对 `v2091-f1-qbt-csr` 的同夜基线 **`Δt <= -0.5 µs`**（单发可见门限）。
- **P2（定点收益）**：`nosok` 占比最高的用例族（`c5-d3-*`、`nofit-cid-*`、`kW-k31-hot` 对应格）降幅 **>= 3 %**；
  `c4`（`nosok` 极小）允许 `|Δt| < 0.5 µs` 不动 —— 若 `c4` 反而变慢 > 1 %，判为负。
- **P3（无回归）**：8/8 Pass，`c1/c2/c7/c8` 逐格 `|Δt| <= 0.2 µs`（本包不改这些格的通路，动了就是体积税）。
- **P4（反证即撤）**：若 P1 与 P2 同时不成立，本机制（`!spOK` 批处理）判为 **值 0**，不再衍生；
  且**不得**用"再叠 Lever A"解释失败 —— Lever A 已被第 2 节证伪。

---

## 7. 预期增益 `[UNVERIFIED]`

- 结构上每条 `!spOK` 查询省掉：1 次 `GatherMask` 的 V→S 依赖（`PipeBarrier<PIPE_ALL>`）+ 1 次标量回读 `nh`。
  按 `FACTS.md`「每查询 V→S 是结构价」的口径，收益 ∝ `nosok / 总查询数`：
  `c5-d3-*`（`nosok` 864/892）与 `nofit-cid-*` 最可能读数，`c4`（`nosok = 4`）预期 ≤ 噪声。
- 无实测 ⇒ **不得**写成"已提速"。反证条件见 P4。

## 8. 其它自检

- 4 文件 `< 399 360 B`；`CRLF = 0`；`workspace = 0`。
- 禁用项零命中：`(float)(<unsigned>)`、`Muls<int32_t>`、`RoundMode::CAST_FLOOR`、`Select(`、`Duplicate<int64_t>`。
- 探针全部在 `#ifdef RADIUS_PROBE` 内（本包新增的 `RadiusProbeHook(14, 1)` 在 `!spOK` 批头，编译期即消失）。
- `PipeBarrier<PIPE_V>()` 覆盖批内相邻 `GatherMask` 写同一 tensor 的每一对；`PipeBarrier<PIPE_ALL>()` 只在批尾一次（跨 pipe 可见性）。
'''

with io.open(DST, "w", encoding="utf-8", newline="\n") as f:
    f.write(T)
bad = [c for c in T if ord(c) < 0x20 and c not in "\n\t"]
print("written", DST, len(T.encode("utf-8")), "B  CRLF=", T.count("\r\n"), " ctrl=", bad)
