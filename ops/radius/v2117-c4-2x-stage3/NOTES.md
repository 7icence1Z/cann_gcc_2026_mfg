# v2117-c4-2x-stage3 —— 阶段 5 邻域「按行合并 run」：每格 27 次 DataCopyPad → 9 次

## 0. 一句话

c4 的 452 µs **不是**算术问题，是**每格流水线摊销不足**：c4 的格表是 17×17 = **289 格**、每核只有
**556.8 条查询 ⇒ 1.93 条查询/格**，而每格要付「27 次池 DMA + 704 lane 排池 + 5 次 Gather」这套固定开销。
本包把**同一行三格在 GM 里本就连段**这件事用起来，把每格 27 次池 DMA 压到 9 次（DD=2；DD=3 是 36→12），
**池内点集合与顺序逐点不变**。这是对「每格固定开销」这一项的第一次正面削减。

## 1. 血统与唯一变量

| 项 | 值 |
|---|---|
| 血统包 | `ops/radius/v2116-t29-combo` |
| `op_kernel/radius.cpp` md5 | `f215457a977a5f2d7104b04cf551a31f`（295 891 B） |
| `op_kernel/tiling_key_radius.h` md5 | `afada4ae46bf3485043760dd0bd40bde` |
| `op_kernel/radius_tiling.h` md5 | `1036a15004028cf2b3069319c56a7618` |
| `op_host/radius.cpp` md5 | `0fecb0d80f030b3da24c74daea503df4` |
| **唯一变量** | `op_kernel/radius.cpp` **L4554–4592**（阶段 5 邻域建表 + 取证探针 22/23） |
| 其余三个文件 | **逐字节未动**（md5 同上，A5 已对账） |

改动只有两处，都在 `RadiusGlobalCSR` 阶段 5 的 `if (real > 0 && al64 <= pcap)` 之前：

1. **L4554–4585**：邻域枚举由「逐格 push」改成「**逐行 run**」。
   - 老：内层 `dx` 循环对每格 `sCell[nsl]=cc; sCnt[nsl]=ccnt; used += (ccnt+7)&~7;` ⇒ 内点格 **9 条**列表项。
   - 新：`xlo..xhi` 取本行**有效**的 x 邻格（边界自动退化成 2 格/1 格），`sCell[nsl]=cf0`（行首格）、
     `sCnt[nsl]=rlen`（行内计数之和）⇒ 内点格 **3 条**列表项（DD=2）/ 9 条（DD=3）。
2. **L4587–4593**：`#ifdef RADIUS_PROBE` 下加 `RadiusProbeHook(22, nsl)` / `(23, used>>3)`（AGENTS §9⑳ 机制激活取证）。

**合法的依据（逐行核过，不是推断）**：`RadiusCsrPrefixVec`（L3830–3881）
`Cast(offT, E = A - src)` ⇒ `cOff` 是**全局互斥前缀**；`Cast(totT, src)` ⇒ `cTot` 是**全局逐格计数**；
故格 `cc` 的数据区恒为 `[cOff[cc], cOff[cc]+cTot[cc])`、且 `cOff[cc+1] = cOff[cc] + cTot[cc]`。
同一行内 `cc(cx-1)/cc(cx)/cc(cx+1)` 的 `cc` 必然相邻（`cc = x0 + y0*gx + z0*gxy`）⇒ **三格在 `gSX/gSY/gSJ` 里就是一段连段**。
一条 run 用一次 `DataCopyPad`（`blockLen = rlen*4`）即可，pool 里的拼接顺序仍是「x 升序 → y → z」，与父包逐点相同。
填充循环（L4624–4641）**一字未改**：它本来就按 `sCell[s]/sCnt[s]` 走 `cstart = cOff[sCell[s]]`、`wr += (ccnt+7)&~7`，
所以「列表项 = 一条连段」正是它天然支持的口径。唯一语义差别是 **8 对齐补空从每格一次变成每 run 一次** ⇒ `used/al` 只会变小。

## 2. 为什么不违反 32 B / UB / 冻结区

- `wr += (rlen+7)&~7`（L4582 与 L4648 同式）⇒ 池内每个目的基址 `u.ppx[wr]` 恒为 8 lane = **32 B** 的整数倍；
  `blockLen = rlen*4` 与父包 `ccnt*4` 同类（`DataCopyPad` 负责尾部补齐）。
- UB 布局**一个字节没动**：`RadiusCsrUB<2>::ubEnd = 188 928 B = 184.5 KiB ≤ 188 KiB`，
  `build/v2117_verify.py` 段 0b 把 struct 里 **27 个 tensor 的基址**全按 `DD=2` 求值后逐项断言 `%32==0`，
  并复核父包 5 个 `static_assert` 基准值（oPX/oHT/oHV/oR3/ubEnd）**未变**。
- `workspace_bytes` 仍严格 `= 0`（host 未动）、4 文件合计 **329 722 B < 390 000**、全 LF。
- 冻结区未动：本包只**新增**目录；父包 4 文件 md5 复算未变（`_prefire_check.py` A5）。
- 无新增 `SetFlag/WaitFlag` 编号、无新增 `PipeBarrier`、无 `SyncAll` 位置变化 ⇒ 跨核控制流一致。

## 3. 瓶颈定位（本地计数器，**只证结构，不是性能读数**）

判题机读数（lead 转述，`[REAL PLATFORM]`）：c4 **452 µs** / `tbest` **82.8 µs** = 5.46×。
本机 40 线程真同步探针（`build/v2117_probe.py`，proxy `c4-k64`：n=20480, m=22272, r=0.126, D=2, k=64）逐核：

| 量 | 每核 | 说明 |
|---|---|---|
| `nq` | 556.8 | 查询数 |
| **格数（`qn>0`）** | **289 = 17²** | `spOK=289`、`nosOK=5`、`halo=0` |
| **查询/格** | **1.93** | ← 关键：每格流水线只摊到 1.93 条查询 |
| `lane` | 3 782 269 | ≈ 6 790 lane/查询 ≈ 106 cycle/查询（64 lane/cycle） |
| `gmask` | 557 | 1 次/查询 |
| 池 DMA（父包） | 289×27 = **7 803** | 3 平面 × 9 邻格 |
| `bar` | 2 585 | 屏障单价 ≈1.04 cycle ⇒ 2.7 k cycle，**可忽略** |

⇒ 由 452 µs 反解 ≈ **723 k cycle/核 = 1 300 cycle/查询**；而向量算术只占 ≈100 cycle/查询，
**其余 ~92% 是「每格固定开销 ÷ 1.93」**。每格固定项：27 次 `DataCopyPad`（含 `PIPE_ALL` 落地等待）、
704 lane 排池（`RadiusSortPoolG`：`Sort32`×22 + 两级 `MrgSort` + 5 次 `Gather` 平面换位）、
4 次 poison `Duplicate`（4×704 lane）、`qcb` 2 次 DMA、每批 `PIPE_ALL`。

可拆分口径（**只用结构计数，不当性能证据**）：`no_s5` 消融把 UB 标量计数打到 171.2/查询（父包 172.3），
说明「逐查询的那点标量」不是主项 ⇒ 主项确实是**每格**这一侧，与 1.93 查询/格的摊销结论一致。
⚠️ **否掉一条读数**：探针里阶段 5 每查询 150.7 k「UB 标量」是**假数** —— `build/v2098_us4/shim2098.h` 没有
`int64` 的 `Cast` 重载，`Cast(row64,row32,…)` 退化成逐 lane `GetValue/SetValue` 循环把计数器打爆。
真正的逐查询标量只有 4 次（`qcb`×2、`qif`、`pCN[qi]` 一次 GM 标量存）。**这条假数不进任何结论。**

## 4. 预期增益与预登记判据

**预期 [UNVERIFIED]**（本机无 NPU，不能测；以下全是模型账）：
每格少 `18` 次池 DMA、每核少 `289×18 = 5 202` 次。若单次池 DMA 的 issue+落地摊销值 40–80 cycle，
则省 `208 k–416 k cycle/核` ⇒ c4 **452 → 322 … 192 µs**（中位 ≈250 µs）；
若它只值 ~15 cycle（GM 已热、带宽没打满），则省 ~78 k cycle ⇒ **452 → 403 µs**。
⇒ **本包单独不足以稳进 <220 µs**，它是把「每格固定开销」这一项砍掉三分之二的**第一步**（见 §6）。

**预登记判据（发炮后按此判，不许事后改）**
1. `c4 < 430 µs` ⇒ 机制**至少部分兑现**；`c4 < 380 µs` ⇒ 兑现过半；`c4 < 300 µs` ⇒ 命中乐观端。
2. **反证**：`c4 ≥ 445 µs` ⇒ 否掉「每格 DMA 次数是 c4 主项」这一读法，同时否掉 §3 的摊销模型，
   §6 的三条后续必须先重做计数再谈。
3. **不许副作用**：c3/c5/c6（同样走 40 核 CSR 臂，DD=3 档 36→12）任一格变慢 > 2% 即视为负结果；
   c1/c2/c7/c8 不经过本路径（`RadiusGlobalCSR` 只在 `USE_CSR` 臂），**若它们动了说明门控被误伤**。
4. 8/8 Pass；任何一格 WA/RE 直接判负。

## 5. 为什么不发「更大格」

`spOK` 的闸是 `al64 <= RadiusCsrUB<DD>::nmax`（DD=2 时 `nmax = 1024`）。c4 现在 `al64 ≈ 704–768`，
把格放大到「5 条查询/格」会把池推到 2 700–3 000 lane ⇒ **`spOK` 直接关掉、退化成标量插入排序**（更慢）。
放大格的正确做法必须同时把 `nmax/spcap/spA/spB` 抬到 4096（UB 从 184.5 KiB 再吃 ~100 KiB）—— 这是**另一个变量**，
不在本包内，已列入 §6①。

## 6. 后续（按性价比排序，各是一个独立变量）

1. **放大格 + 抬 `nmax` 到 2048/4096**：把「查询/格」从 1.93 抬到 5–8，每格开销摊薄 2.5–4×。
   代价：`sramp/off8/spA/spB` 翻倍占 UB（当前 184.5 KiB 已贴 188 KiB，必须先腾 ~100 KiB —— `row32/hblk` 是候补）。
2. **`qsArm`（逐查询 96 lane 小排序）在 `ignSame` 下也走**：`qsWant` 现在有 `!a.ignSame` 门，
   而 c4 的探针显示 `qsArm` 只被选 5 次、589 次全走排池 ⇒ 若 c4 的 `ignSame` 为真，这是**每格 ~1 000 cycle 级**的浪费。
3. **`qn` 很小时跳过排池**：`qn == 1` 时池排序对单条查询毫无价值（TOP-2 臂本来就是为此存在）。

## 7. 本包没做什么（诚实清单）

- **没做**空间分片/点重排（那是真正的 2× 方案，见 `build/research/c4` 的设计稿），因为要动阶段 3/4 的全局表结构。
- **没做**任何时间测量，也没引用任何本地时间；所有 µs 数字只有两个来源：判题机（lead 转述）与模型推导。
- **没动** host/tiling/probe 号位之外的任何文件；没有 `git add/commit`。

## 8. 验证（`build/v2117_verify.py`）

段 0 静态（本机可判真）：4 文件 329 722 B < 390 000 / 全 LF / 6 类禁项（`(float)(<无符号>)`、`Muls<int32_t>`、
`Duplicate<int64_t>`、`Select(`、`CAST_FLOOR`、`PRINTF/getenv`）**新增行为 0** / **27 个 UB 基址全部 %32==0** /
UB 峰值 188 928 B / 父包 5 个 `static_assert` 基准值未变 / 池填充 8 lane 步长公式在场。
段 1 判题拓扑语义：`build/v2108_verify/_run_v2108_child.py` 的 **40 线程真同步** 驱动，A 列 = 标量链、
B 列 = 40 核真同步，逐字节比对 7 个 c4 用例（k64/sparse/dense/same+ign/k32/hot/m=81920），
要求 `A==B`、`ok=40/40`、`Σnq == m`、`unwritten=0`、`viol=0`、`aln/bad=0`。

### 8.1 实测输出（`python -B build/v2117_verify.py`，21 项全绿）

```
-- c4-k64         A==B=True  ok=40/40  nqsum=22272/22272  unw=0/0  viol=0
-- c4-sparse-r01  A==B=True  ok=40/40  nqsum=16384/16384  unw=0/0  viol=0
-- c4-dense-r20   A==B=True  ok=0/40   nqsum=8192/8192    unw=0/0  viol=0  （预期回退臂）
-- c4-same-ign    A==B=True  ok=40/40  nqsum=16384/16384  unw=0/0  viol=0
-- c4-k32         A==B=True  ok=40/40  nqsum=8192/8192    unw=0/0  viol=0
-- c4-hot         A==B=True  ok=40/40  nqsum=8192/8192    unw=0/0  viol=0
-- c4-m81920      A==B=True  ok=40/40  nqsum=81920/81920  unw=0/0  viol=0
GM DMA 基址 32 B 对齐 aln=720,520,0,520,160,280,2560 / bad=0
RESULT: PASS（21 项检查全绿）
```

**`c4-dense-r20` 的 `ok=0/40` 是继承的，不是本包造成的**：同一用例跑父包
（`python -B build/v2117_verify.py c4-dense --pkg=v2116-t29-combo`）同样 `ok=0/40`，
A==B/unw/viol/aln 也全绿 ⇒ `r=2.0` 档池 `al > pcap(4096)`、闸门关掉、两包一起走回退臂。
父包那次唯一不通过的检查是「M1 的 run 步长公式缺席」——**这恰好证明段 0 的静态断言不是空跑**。

⚠️ 驱动自己打印的 `RESULT: FAIL (15 处不通过)` 是 `_run_v2108_child.py` 内置的 **v2108 预登记用例表**
（含「Gs=8 档没有用例覆盖」这类本包无关项）在自检，与上面 7 例的读数无关；本包的判据以上表为准。

### 8.2 `build/_prefire_check.py`（A1–A8）

`0 warn`。A1（329 722 B）/A2（全 LF）/A3（7 类禁项 + 无符号强转探测 6 项）/A4（`workspace=0` 已核）/
A5（父包 4 文件 md5 未改）/A7（探针号 新=[…,22,23] vs 旧=[…,21]，**22/23 是本包新号**）/A8（NOTES 三要素）
**全绿**；只有 A6 报 2 条 err，且**是这把脚本自己的自检失败、不是本包的形态问题**：
它 `A6 锚点：批次1 L0 / 批次2 L0 / 批次3 L0`、`hPl 池 DMA 站数 0` —— 这两项是给
`v2118-c3c5-fp16-fast` 写死的（`[v2118 · 变量 1/2/3]` 锚点 + `hPl` 池），换包必然找不到。
证据：`python -B build/_prefire_check.py v2118-c3c5-fp16-fast` ⇒ `RESULT: PREFLIGHT OK (err=0 warn=0)`。
A6 的**真实意图**（新增 `DataCopy` 长度是 16 half 的整数倍、UB 目的基址 32 B 对齐）由
`build/v2117_verify.py` 段 0b/0c/0d 覆盖（27 个 UB 基址 `%32==0` + 池 DMA 基址恒为 `u.ppX[wr]` 且 `wr` 恒 8 lane 步进）。

### 8.3 一条读数我不用

探针的 `dma` 列（`build/v2117_probe.py`，父包 c4-k64 = **14**）**不是 `DataCopyPad` 发射次数**
（每核 289 格 × 27 = 7 803 次，差三个数量级）⇒ 那列只统计了 shim 里少数几个被替换的调用点。
§3 的「27 → 9」是**数代码**得出的（父包内层 `dx,dy` 3×3 各 push 一条、填充循环每条 3 个平面 DMA），
**不是**从这一列读出来的。

⚠️ **AGENTS §4 第 6 条**：本地绿 ≠ 真机不炸；本地不产生任何时间证据。收益一律 `[UNVERIFIED]`。
