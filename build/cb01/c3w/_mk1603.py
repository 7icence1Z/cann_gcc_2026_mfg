# -*- coding: utf-8 -*-
import io

APPEND = """
---

## 9. [v1603 · 本包唯一变量] `ignSame` 自身剔除：从「落槽阶段」挪回「掩码层」

### 9.0 血统与指纹

| 包 | 字节 | 行 | md5 |
|---|---|---|---|
| `v940-c2vec`（基线） | 134 063 | 2 201 | `3FDCDA816CE866E4E122719D2524F237` |
| `v1602-idrowg`（父包，六门绿） | 147 959 | 2 347 | `80348C4334EC9BD308DEF5DF340BFAF5` |
| **`v1603-idrowgsc`（本包）** | **149 981** | **2 367** | **`A843F5C62014FCB466BAE1169DFB8133`** |

`op_host/radius.cpp` / `radius_tiling.h` / `tiling_key_radius.h` 与 `v1602` **逐字节相同**（`0EF3BB2B` / `1036A150` / `617ECDA0`）。
`_prefire_check` 对父包：**新增/改动 22 行、0 err、0 warn、PASS（可发）**。CR=0，LF=2 367。

### 9.1 唯一变量（具体到行）

1. **L1127 `idRowGate` 与 L1286 `rowOK`：各自删掉一个 `&& (!a.ignSame)` 因子**（两处，逐字）。
   理由：下面第 2 条让掩码与「不含自身」一致 ⇒ 门里的那一条是历史保守门，可以松。
2. **L1313（`PipeBarrier<PIPE_V>()` 之后、`int64_t cntq` 之前）插入自身位清零**，共 12 行（含注释）。
   定位 = **标量减法** `selfLane = qi - nbase`；字 = `selfLane >> 5`、位 = `selfLane & 31`（**LSB-first**，`v653-bitscan` 8/8 真机判）；
   实质语句只有一条：`mk32.SetValue(mw, mk32.GetValue(mw) & ~(1u << bit));`，两侧各一道 `PipeBarrier<PIPE_ALL>`。
   **零向量 op。**

### 9.2 ⚠️ 三处「事后剔除」**故意不删**（与派工单不同，这是本包唯一的偏离，理由如下）

`L1350` / `L1473` 的 `if (g == qi) continue`（以及 2-packed 支的 `if (g != qi)`）**保留**。
理由：**多批（`a.seg`，`bx>1`）时 `qi` 落在别的批里，`selfLane = qi - nbase` 越界 ⇒ 本块清不到位 ⇒ 事后剔除仍是必需的。**
`rowOK` 要求 `!a.seg`，而 `!segGate` 的 32 段压实支两条路都会走 ⇒ 只有"单批 + 清位"这一组合能省掉事后剔除。
删掉它们只省「每命中 2 次比较」，却会在多批格上造成**少剔一个自身 = 输出多一个 `j==i` = WA**。**不值得。**
⇒ 清位 + 保留剔除 = **幂等**：清过之后 `sel` 里没有自身 ⇒ `g != qi` 恒真 ⇒ 那两行变成免费的空转，不会重复剔除（重复剔除在语义上也不可能发生）。

### 9.3 预期增益（两个世界，都写清）

| 世界 | 本包行为 | c3 | Δ均分 |
|---|---|---|---|
| `ignSame = 0` | 清位块整体不成立 ⇒ 与 `v1602-idrowg` **逐字节同** | `48.53 µs` | **+1.934** |
| `ignSame = 1` | `rowOK` 首次可用（原先门恒假） | `49.38 µs`（`48.53 + 0.85` 清位税） | **+1.80** |

**⇒ `v1603` 在任意先验下 ≥ `v1602`**（最坏只输 0.13 均分，赢的幅度是 1.80）。
`p` 区间：`p=22` ⇒ `49.38`；`p=19` ⇒ `69.754 − 18.22 + 0.85 = 52.38 µs` ⇒ `S=44.1` ⇒ **+1.19**。

### 9.4 预登记判据（只判两档，不判"兑现/部分"）

1. **机制跑了没有**：`c3 ≤ 55 µs` ⇒ **位清零真的生效**（`18 µs ≈ 9σ`，c3 的 A/A 噪声 ±2 µs）。
2. **有没有崩坏**：c3 出现任何 **WA** ⇒ 判定为 **§9.5 的截断机制**（唯一能静默 WA 的地方），整包作废。
3. **反证线（本次新增，与上面两条并列）**：若 c3 实测 **`> 55 µs`** ⇒ **每查询 34~48 cyc 的清位税模型错**（说它便宜了或门没开），
   必须在下一包重新标定 `selfLane` 范围判定的次数，不许直接沿用 `+0.85 µs`。

### 9.5 截断风险（唯一能静默 WA 的机制）

`L1472` 的 `if (nh > 32) { nh = 32; }`：清位让 `nh` **少 1**，可能把一条本该被截掉的命中"救回来"。
逐位论证：一个 32-lane 段的真掩码最多 32 个命中 ⇒ `nh ≤ 32` **恒成立**，这一行是纯防御 ⇒ 清位只让 `nh` 更小，
**救回命中在结构上不可能发生**（要"救回"得先有 `nh > 32`，而它的唯一来源是 `GatherMask` 出参异常）。
⇒ 该风险**已由本地用例实打**：`_suite_vec` 的 `ign-d2-n1025`（`n=m=1025`、`same=True`、`r=6.0` 稠密、`k=16`）
正是"自身所在段顶满"的形态，与 `v940` golden **8/8 逐字节相同**。

### 9.6 机制真跑次数（**控制流算术，不是插桩**，`AGENTS §9 ⑳`）

| 分支 | 触发条件 | c3（`bn=40`）预期次数 | 依据 |
|---|---|---|---|
| `rowOK` | 9 项全真 | **40/40 核** | `nslot = 32×64 = 2 048 ≤ 4 096`；`segGate = 2 048 ≤ 4 096`；`ntab = 2 048 ≥ 8`；k=64 ✓ |
| 位清零块 | `a.ignSame` 且 `selfLane ∈ [0, valid)` | **每查询 1 次 × 1 250 查询**（`m = 1 250`） | 单批 ⇒ 自身恰在一个块内；其余 15~19 块只付 2 cyc 范围判定 |
| 事后剔除 | 清位后 `g != qi` 恒真 | **0 次**（全部空转） | 幂等 |

**⚠️ 这仍是算术，不是计数。** 交付的镜像里没有一条计数器；本地 `ignSame=1` 的覆盖只有
`_suite_vec` 的 2 例（`ign-d2-n1025`、`ign-d3-n1025-f16`）+ `_golden_cmp`/`pc40` 的 `cells-ign-k16`（3 例，都不是 c3 形状）。
**"c3 上跑 1 250 次"这句话只能由判题读数间接证实（§9.4 第 1 条）。**

### 9.7 本地门禁（六门全绿，逐条命令见 `build/cb01/c3w/V1603.md`）

`_suite_vec` 29/29 · `_suite_cells` 8/8 · `_suite_seg` 13/13（该套件自带"同义反复"警告，照记）·
`_golden_cmp v940-c2vec` 8/8 逐字节 · `_golden_cmp v1602-idrowg` 8/8 逐字节 · `_prefire_check` 0 err/0 warn ·
`v1032_pc 40` 8/8（含 `cells-ign-k16`）。

### 9.8 ⛔ 本包没有、也**不许**有的东西

- **没有 `v663` 的 `NB` 闸**：`mkw` 的字节数由 `NB >> 5` 定，与位清零写的是同一块 UB ⇒ 两条闸会交互，另开包。
- **没有动 `segGate`**：它是 c6 的事。
- **发炮前不改任何既有包**（`v940-c2vec`、`v1602-idrowg` 目录零改动，本包是整目录复制后新建）。
"""

p = 'ops/radius/v1603-idrowgsc/NOTES.md'
old = io.open(p, encoding='utf-8', newline='').read()
assert '## 9. [v1603' not in old
io.open(p, 'w', encoding='utf-8', newline='\n').write(old.rstrip('\n') + '\n' + APPEND)
print('NOTES.md ->', len(io.open(p, 'rb').read()), 'B')

V = """# V1603 —— `v1603-idrowgsc` 建包过程与三件证明

血统 `ops/radius/v1602-idrowg/`（整目录 `shutil.copytree`，父目录零改动），唯一变量 = `IGNSAME.md` Q2 那 5 行。

## 0 指纹

| 文件 | 字节 | 行 | md5 | CR |
|---|---|---|---|---|
| `op_kernel/radius.cpp` | **149 981** | **2 367** | **`A843F5C62014FCB466BAE1169DFB8133`** | 0 |
| `NOTES.md` | 见文件 | — | — | 0 |
| `op_host/radius.cpp` | 12 394 | — | `0EF3BB2B`（= 父包） | 0 |
| `op_kernel/radius_tiling.h` | 1 562 | — | `1036A150`（= 父包） | 0 |
| `op_kernel/tiling_key_radius.h` | 322 | — | `617ECDA0`（= 父包） | 0 |

`_prefire_check': 新增/改动 **22 行**、0 err、0 warn、`PASS（可发）`。

## 1 改了什么（三处，逐字）

1. **L1127 `idRowGate`**：删 `&& (!a.ignSame)`。
2. **L1286 `rowOK`**：删 `&& (!a.ignSame)`。
3. **L1313 之后插入 12 行**（注释 8 + 代码 4）：`selfLane = qi - nbase`；`mw = selfLane >> 5`；`mk32.SetValue(mw, mk32.GetValue(mw) & ~(1u << (selfLane & 31)));`，两侧 `PIPE_ALL`。

**偏离派工单的一处（已在 `NOTES.md §9.2` 论证）**：`L1350` / `L1473` 的事后剔除**不删** —— 多批时 `qi` 落在别的批 ⇒ `selfLane` 越界 ⇒ 本块清不到位，事后剔除仍必需。`rowOK` 要求 `!a.seg`，所以两种情形各自自洽，且**幂等**。

## 2 三件证明

### ① 位序与截断（`ignSame=1` + 自身在块内 + 顶满）
`_suite_vec` 的 **`ign-d2-n1025`**（`n = m = 1025`、`same = True`、`r = 6.0` 稠密、`k = 16`）与 **`ign-d3-n1025-f16`**（`D=3`、fp16、`k=8`）：
`n = m` ⇒ 查询即点 ⇒ `qi ∈ [0, nbase+valid)` 恒成立 ⇒ **清位块必然执行**；稠密 ⇒ 自身所在 32-lane 段顶满 ⇒ 正是"`nh` 32→31"的形态。
两例均与 `v940` golden **逐字节相同** ⇒ 位序（LSB-first）与截断（`nh ≤ 32` 恒成立，纯防御）**都对拍了**。

### ② 两个世界
| 世界 | 对拍对象 | 结果 |
|---|---|---|
| `ignSame = 0` | `_golden_cmp v1602-idrowg v1603-idrowgsc` | **8/8 逐字节相同** ✅ |
| `ignSame = 1` | `_golden_cmp v940-c2vec v1603-idrowgsc` | **8/8 逐字节相同** ✅ |

### ③ 六门全绿（命令逐字可复跑）
```
python -X utf8 -B build\\_suite_vec.py v1603-idrowgsc                 -> PASS (0/29)
python -X utf8 -B build\\_suite_cells.py v1603-idrowgsc              -> PASS (0/8)
python -X utf8 -B build\\_suite_seg.py v1603-idrowgsc                -> PASS (0/13)  [套件自带"同义反复"警告]
python -X utf8 -B build\\_golden_cmp.py v940-c2vec v1603-idrowgsc    -> PASS (0/8)
python -X utf8 -B build\\_golden_cmp.py v1602-idrowg v1603-idrowgsc  -> PASS (0/8)
python -X utf8 -B build\\_prefire_check.py ops/radius/v1603-idrowgsc --parent=ops/radius/v1602-idrowg -> PASS（可发）
python -X utf8 -B build\\v1032_pc.py v1603-idrowgsc 40                -> PASS (0/8)，含 cells-ign-k16 A==B: True
```

## 3 插桩执行计数（**控制流算术，不是插桩**）
`rowOK` = **40/40 核**（`nslot 2 048 ≤ 4 096`、`segGate 2 048 ≤ 4 096`、`ntab 2 048 ≥ 8`、k=64）；
清位块 = **1 250 次**（每查询 1 次，其余 15~19 块只付 2 cyc 判定）；事后剔除 = **0 次**（幂等空转）。
**⚠️ 交付镜像里没有计数器；上述三行是算术。** 本地 `ignSame=1` 覆盖只有 3 例，且都不是 c3 形状。

## 4 记账
- 预期：**`+1.80`（`ignSame=1`）/ `+1.934`（`ignSame=0`）**；任意先验下 **≥ `v1602`**（最坏 −0.13）。
- 反证线：c3 `> 55 µs` ⇒ 清位税模型错；c3 任何 WA ⇒ 整包作废。
- **未发。零平台、零探针、零 git。**
"""
open('build/cb01/c3w/V1603.md','w',encoding='utf-8',newline='\n').write(V)
print('V1603.md ->', len(V.encode('utf-8')), 'B')
