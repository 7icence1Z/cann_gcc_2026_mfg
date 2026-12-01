# v2059-us4-directcs —— `RadiusSmallDirect` 批内压实：屏障 `3·rem → 3`

| 项 | 值 |
|---|---|
| 血统（父包，**只读不改**） | `ops/radius/v2058-t8-halo2d-ycast/` |
| 父包 `op_kernel/radius.cpp` | `363754 B` · md5 `A892BCC3B4FE6F527140D2F9718FD87E` · 5798 行 |
| 本包 `op_kernel/radius.cpp` | **`367858 B`** · md5 **`3305F02E22094087518A4A664790DEBD`** · 5837 行 · CRLF `0` |
| 其余 3 文件 | 逐字复制（`op_host/radius.cpp` `18571 B` `7183FFB1…`、`radius_tiling.h` `1562 B` `1036A150…`、`tiling_key_radius.h` `3430 B` `AFADA4AE…`） |
| **上传的 4 文件合计** | **`391421 B`** < `399360 B` 红线（本 `NOTES.md` 不上传，不计入；`_prefire_check` 实测 PASS） |
| 唯一变量 | `RadiusSmallDirect` 批内 `Duplicate/GatherMask/Adds` 的**屏障数**（`op` 条数与长度逐字不变） |

---

## 1. 唯一变量：到底改了哪几行

`python difflib` 逐行对齐（父 5798 行 → 本 5837 行，**+39 行，全部是注释 + 2 行 `static_assert`**）：

| 父包行 | 本包行 | 内容 |
|---|---|---|
| L2767 之后 | **L2767-2771**（+5） | `static_assert(NBB <= 6144u)` / `static_assert(NB * 3u == 6144u)`：把 `oRAW` 的 24 KB 容量钉成编译期事实 |
| L2975-2977（3 行） | **L2980-2992**（13 行） | `LocalTensor<float> tmpf(TPosition::VECCALC, oTT, NB)` → **`tmpB(TPosition::VECCALC, oRAW, NBB)`**（`oTT` 还给 `tt`，两缓冲从此不别名；其余是论证注释） |
| L3072（1 行注释） | **L3094-3110**（17 行） | 机制注释：`3·rem → 3` 的等价性与槽步长为什么必须是 `as` |
| L3074-3080（7 行：循环头 + 逐查询 `CompareScalar`） | **L3112-3117**（6 行） | **第 1 段**：`for (t<rem) Duplicate(tmpB[t*as], -1.0f, kk8)` |
| L3088-3091（4 行：`uint64_t selv` + `GatherMask(tmpf…)`） | **L3125-3130**（6 行） | **第 2 段**：`for (t<rem) GatherMask(tmpB[t*as]…)`，`selv` → `uint64_t selvV[4]`（逐条独立） |
| L3095-3096（2 行：`Adds` + `PipeBarrier`） | **L3134**（1 行） | **第 3 段**：`for (t<rem) Adds(cS[rowOff_t], tmpB[t*as], 0.0f, kk8)` |
| L3099 之前 | **L3136**（+1） | 批尾 1 道 `PipeBarrier<PIPE_V>()`（WAR：下一轮 `Duplicate` 覆写 `tmpB`） |

⭐ **`batchMask` 不是本发引入的**：父包 L3066 已有 `const bool batchMask = (rem >= 2);` 和"整批 1 次
`CompareScalar` / 逐查询 `CompareScalar`"的两支，本包一字未动（复核过父包 L3065-3078）⇒ 本发**只改压实那 3 条 op
的屏障数与发射顺序**，符合"一个变体只改一件事"。

### 屏障账（`rem` = 本批查询数，`Tb = min(4, NBB/as)` ⇒ `rem <= 4`）

| | 父包 | 本包 |
|---|---|---|
| 整批支（`rem >= 2`） | `rem × (Dup→V→Gather→V→Adds→V)` = **`3·rem`** 道 | `Dup×rem →V→ Gather×rem →V→ Adds×rem →V` = **3** 道 |
| 单查询支（`rem == 1`） | `V,Compare,V, Dup,V,Gather,V,Adds,V` = 5 道 | 同式提到循环外 + 3 段各 1 条 = **5 道（不变）** |

⇒ `Δbar = -3·(Σrem − 批次数)`，且 `rem == 1` 的批**净变化恒 0**。

---

## 2. 为什么是 Option B（`oRAW` 上不相交槽），不是 Option A（直接压实进 `cS`）

Option A（`GatherMask` 的落点直接写 `cS[rowOff]`）看起来更省一条 `Adds`，但**写外延是 32 B 粒度**：
`GatherMask` 会把 `[selv, ceil8(selv))` 这段垃圾写下去，而 `ceil8(nvu)` 可达 `al`（n=448 ⇒ 448 槽 = 1792 B）。
`cS` 第 `t` 行尾行宽 `kk8 <= 64`，溢出段会踩进第 `t+1` 行、甚至越过 `cS[0, tot8)` 落到 `oIXI`（`ixf`）上 ——
而 `ixf` 正是后续所有 `GatherMask` 的**只读源**。⇒ Option A 是**跨查询污染 + 源污染**，已否决（结构性，不可修补）。

Option B 让每个 `t` 独占 `tmpB + t·as` 一段（`as` 是 256 的倍数，且 `rem·as = tl <= NBB = 4096 <= 6144`），
32 B 粒度垃圾只落在自己槽内；`Adds` 再按 `kk8` 精确长度抄进 `cS`，把垃圾挡在 `cS` 之外 ⇒ **`cS[0, tot8)` 逐位等于父包**。

---

## 3. UB 生命周期证明（`oRAW` 借用的合法性）

`oRAW = 74240`，长 `24576 B`（`NBB = 4096 float = 6144` 槽位口径）。父包里 `oRAW` 用于 `rawY`/`x` 的
**解交错暂存**，`radius.cpp` 内该段的最后一次**读**发生在构造 `ix`/`ixf` 的 `Gather` 之后（本包 L2960 附近），
`tmpB` 的第一次**写**在 L3112（压实循环内）⇒ **生命周期严格不交叠**，中间还隔着 `PipeBarrier<PIPE_V>()`（L3050 段）与
`PIPE_ALL`（`ignSame` 支）⇒ V 流水上不存在对 `oRAW` 的悬挂读写。

- `rawYf` 在 **`oRAWH = 98816`**（另一段 12 KB），本发**完全不碰**；
- `oYDC = 164480`、`uEnd = 166016` **未移动**，`static_assert(uEnd <= 188·1024)` 仍过 ⇒ UB 预算不变；
- `cS` 仍在 `oIX`、`qv` 仍在 `oIX + 4096u`，两者都不动 ⇒ **没有第二次布局位移**（AGENTS §5 第 5 条：布局整体移位
  会惩罚没碰的 shape），本发是"零位移"的纯借用。

---

## 4. 逐位等价论证

第 `t` 槽的内容与父包 `tmpf` 第 `t` 轮的内容**逐个相同**：同 `-1.0f` 预填、同预填长度 `kk8`、同 `nvu`、
同掩码字 `mk8U[mOff]`（`mOff = batchMask ? t·as/32 : 0`，**与父包同式**）、同 `Adds` 长度 `kk8`、同行偏移
`(q0+t)·kk8`。`selvV[t]` 只是 `GatherMask` 的引用左值、永不读（父包 `selv` 同义）⇒ 结果与父包**逐 bit 相同**。

不变式 `(kk8 != kk) ⇒ p0/p1 必须 64 B 对齐`、`32 B 写粒度`、`as % 256 == 0`、`Tb >= 1` 都未被触碰。

---

## 5. 门禁结果（全部本机、**只证语义与执行次数，不证时间**）

| 门 | 命令 | 结果 |
|---|---|---|
| 申请前体检 | `python -X utf8 -B build\_prefire_check.py ops/radius/v2059-us4-directcs` | **PASS**（0 err / 0 warn，0 CRLF，< 390 KiB） |
| 69 用例三列对拍 | `python -X utf8 -B build\v2059_us4_gate\gate_v2059.py` | **PASS** `0 处不一致 / 69 次对拍`（`bn=1/20/40`、`ignSame`、`k%8!=0`、`FP16=0/1`、`DD=2/3`、`n=448..2048`、`m=1..256`） |
| 跨查询污染压力门 | `python -X utf8 -B build\v2059_us4_gate\stress_crossq.py` | **PASS** `0 处不一致 / 11 用例`（`selv > kk8` 稠密 + 稀疏交错） |
| **入口路插桩门（本发唯一的真覆盖）** | `python -X utf8 -B build\v2059_us4_gate\instr_barriers.py -v` | **PASS** `0 处异常`，**进臂 14/16**，逐格 `Δbar == -3·(Σrem − 批次数)`、`Δvec == Δgmsk == 0`、输出逐字节相同 |

插桩门读数（父包 → 本包，`bar` = `PipeBarrier` 执行次数）：

| 用例 | bn | bat / Σrem / bm | `bar` | `Δbar`（预期） |
|---|---|---|---|---|
| `k17-n448-m32-d3` | 1 | 8 / 32 / 8 | 184 → **112** | `-72`（`-72`） |
| `k17-n512/d3`、`k17-n1024/d3` | 1 | 8 / 32 / 8 | 184→112、185→113 | `-72` |
| `k17-n448-m32-d3` | **20 / 40** | 8 / 32 / 8 | 256 → **184** | `-72` |
| `k25-f16-n2048-m8-d3`（`Tb=2`） | 1 | 4 / 8 / 4 | 84 → **72** | `-12` |
| `k17-f16-n1024-m24-d2` | 1 | 6 / 24 / 6 | 131 → **77** | `-54` |
| `k17-ign-n64-m64-d2`（`ignSame=1`） | 20 | 16 / 64 / 16 | 488 → **344** | `-144` |
| `k17-sparse-r6-m32` | 1 | 8 / 32 / 8 | 162 → **90** | `-72` |
| `xq-dense-m8` / `xq-sparse-m16` | 1 | 2/8、4/16 | 60→42、94→58 | `-18`、`-36` |
| `k24-m5-n448` / `k32-m5-n448`（**`rem=1` 尾批**） | 1 | 2 / 5 / 1 | 44→35、48→39 | `-9`（只第 1 批省，第 2 批净 0） |
| `CTRL-r0-m32`（`r=0` 闸）、`CTRL-k17-m1`（`m·k%8≠0` 闸） | 1 | 0 / 0 / 0 | 0 → 0 | `0`（**不该进**，验证闸门位置） |

---

## 6. ⚠️ 本包发现的最要紧一件事：69 用例门对本发**零覆盖**

`gate_v2059.py` 的 `T` 列把驱动里的 `RadiusRunRange<DD, FP16>(a)` 改成 3 参 ⇒ 走的是
`RadiusSmallDirect(…, entryFull = false)`（**回落路**），而这条路上：

1. 形状闸 `(!entryFull) && ((kk & 7) != 0) ⇒ decline` —— **本门 69 条用例的 `k` 全是 17 / 25**（`k%8!=0`）⇒ 全部 decline；
2. 即使 `k%8==0`，还有 64 B 接缝闸 `(kk8 != kk) && (p0 & 63)`，而驱动 `std::vector<int64_t> big(…)+PAD` 只有 **16 B 对齐**
   ⇒ 真机形状也 decline。

插桩实测：那份门禁里 `bat = 0`（`RadiusSmallDirect` 的批循环**执行 0 次**），`PPROBE in=1 body=0`。
⇒ **"69/69 PASS" 对本发改的这 30 行一行都没覆盖**（与 AGENTS §9-⑳ 记的两个反例同类，这是第三例）。
本包为此新建了 `build/v2059_us4_gate/instr_barriers.py`：把驱动换成对 `RadiusSmallDirect(…, entryFull = true)`
（判题真机 `radius()` 入口快路 L5740-5813 的那条）的直接调用、`out` 换 `alignas(64)`、窗口按 `qa` 外扩 ——
**这才是判题机真正执行的那份代码**。

---

## 7. 进臂可达性（判题四格谁进得去）

入口快路（`radius()` L5734-5777）要求 `bx == 1` 且 `(m·k % 8) == 0` 且 `m·k/8` 的 `o1` 行首对齐：

| 格 | 能进？ | 理由 |
|---|---|---|
| c1（`bx=1, k%8!=0`） | **视 `m·k % 8`** | `m=75,k=17 ⇒ 1275 % 8 = 3` ⇒ decline；只有 `m` 使 `17m % 8 == 0`（`m % 8 == 0`）才进 |
| c7 / c8（`bx=1`，含 `by>1`） | **视 `m % 8`**（`k` 为奇数时） | 同上；判题 `m` 未知（AGENTS §0.3 ④），故 c7/c8 是否进臂**未证** |
| c2（`bx>1`） | **不进** | 入口快路 `tvBx == 1u` 硬条件；回落路又逢 `k%8!=0` decline ⇒ 本发对 c2 **恒零影响** |
| 兜底 | — | `nq·kk8 <= 1024`（`k=17 ⇒ nq<=42`、`k=25 ⇒ nq<=32`）且 `n ∈ [64,2048]`、`k ∈ [1,64]` |

⇒ 本发的覆盖面 = "`bx==1 ∧ m%8==0 ∧ n∈[64,2048] ∧ nq·kk8<=1024`" 的那部分查询；**其余情形行为逐字不变**。

---

## 8. 预期增益 —— `[UNVERIFIED]`（本机无 NPU/CANN，按 AGENTS §0.5 的单价算）

- 每批省 `3·(rem−1)` 道 `PIPE_V`；一道 `PipeBarrier<PIPE_V>` ≈ **1.04 cycle**（AGENTS §0.5 第 3 条，`v836` 实测）。
- c1 档（`rem=4`）：每 4 条查询省 9 道 ⇒ **2.34 cycle/查询**；而每查询硬价 ≈ **1240 cycle** ⇒ **≈ 0.19 %**。
- c7/c8 档（`Tb=2` ⇒ `rem=2`）：每 2 条省 3 道 ⇒ 1.56 cycle/查询 ⇒ **≈ 0.13 %**。
- **两者都低于判题机重复性**（c1 ±0.05 µs / 5.13 µs ≈ ±1 %）⇒ **本发单独发炮拿不到读数**。
- **反证条件（预登记）**：若判题 c1 出现 `|Δµs| > 0.10`，则"屏障单价 1.04 cycle"模型或"进臂条件"有一处是错的，
  必须回读 `instr_barriers.py` 的 `bat/Σrem` 与真机拓扑是否一致；若 c7/c8 出现 `> 0.15 µs` 的**变慢**，
  说明 `rem=4` 批的 3 段连发在真机上有未预期的 V 流水压力，整条应回滚。
- **定位**：这不是"提分炮"，是**结构前置件** —— 把"每查询 3 道串行屏障"降成"每批 3 道"之后，
  后续任何**把 `rem` 拉大**的改动（如 `Tb` 提到 8、或 nq 更大）收益按 `3·(rem−1)` 线性放大，
  本包的价值在于**先把这条路的正确性与覆盖率钉死**（此前它是零覆盖的）。

---

## 9. 复现

```bat
python -X utf8 -B build\_prefire_check.py ops/radius/v2059-us4-directcs
python -X utf8 -B build\v2059_us4_gate\gate_v2059.py -v
python -X utf8 -B build\v2059_us4_gate\stress_crossq.py
python -X utf8 -B build\v2059_us4_gate\instr_barriers.py -v
```

三个新脚本都在 `build/v2059_us4_gate/`（新建目录，未改任何既有脚本）：`gate_v2059.py`（由
`build/v2035_us4_body/suite_us4_sort.py` 逐字复制 + 4 处字符串改写）、`stress_crossq.py`、`instr_barriers.py`。
