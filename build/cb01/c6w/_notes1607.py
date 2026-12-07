# -*- coding: utf-8 -*-
import hashlib, io, os
D = r"D:\cann_gcc_2026_mfg\ops\radius\v1607-rowvec\NOTES.md"
t = io.open(D, encoding='utf-8', newline='').read()
assert '\r' not in t
SEC = '''

---

## 10. [v1607 · 本包唯一变量] 命中落槽：逐命中标量 `RadiusPut2` → 整段向量写

**血统**：`ops/radius/v1604-wslot2/op_kernel/radius.cpp`，`md5 A58E1BB06BCA2625667EC1CD944CD409`（142 780 → 本包 `D40228F0DB4C1963BDD61B1EB1B287D6`，+90 行 / +7 428 B）。
**⚠️ 本包不含 `WSLOT` 那一半 —— 父包 `v1604` 是前置。** 本包只把「门已经开了」之后的那一半兑现：
`bs` 那 272 cycle 是 `v1604` 交的，本包交的是 `①掩码字 16 次 UB 读 118.4 + ④索引 16 次 UB 读 118.4 + ③16 道 PIPE_ALL`。

### 10.1 改动（4 处，全部在 `RadiusGridScan` 内）

| # | 位置 | 内容 |
|---|---|---|
| E1 | `segGate` 之后 | `rowPre`（半静态门）：`nslotMax1604 ∈ (4096, WSLOT]` ∧ `!a.seg` ∧ `!a.ignSame` ∧ `!segGate` ∧ `a.k ∈ [1,256] ∧ a.k%8==0` ∧ `DD*4==8` |
| E2 | `ix` 造表之后 | 恒等表 `ixs` 建进**一直空着的 `oIX` 槽**（v427 删表后 `NB*4 B` 仍占着）：`ntab/2` 次 64 位标量写，**每核一次** |
| E3 | 逐查询循环前 | `rowOK = rowPre && bs && sk.burst && ntab >= 8` |
| E4 | `GatherMask` 的 src0 | `rowPre ? ixs : ix`（换表**必须与写端用同一个布尔**，否则"表换了、写端还按旧语义除 `DD*4`"会写错点） |
| E5 | 非 `ignSame` 分支 | 向量写本体 + 三条回退 | 

### 10.2 三条契约的落法（**只许用 {Adds, Cast, Duplicate} + 屏障**）

- **C1 只点选择**：`Adds`(全局号) / `Cast`(加宽落槽) / `Duplicate`(查询号) —— **无** `Sort32`/`MrgSort`/permute `Gather`/`Brcb`
  ⇒ 输出顺序 = 掩码扫描序 = `LSB-first`（`v653-bitscan` 8/8 证实），**first-K 契约不破**。
- **C2 单调前缀**：写索引 `t = qrow + cntq`（**与 `RadiusPut2` 的实参同一表达式**）。⚠️ 与 `v1231-idrow` 的**偏离**：
  它原文写 `q*kk`，只在 `qbase == 0` 时等于 `qrow` ⇒ c6 的 39 个核（`qbase > 0`）会写错槽。**本包一律用 `qrow + cntq`。**
- **C3 对齐只许前导填充**：头段 `hd = (8 - (cntq & 7)) & 7` ≤ 7 个命中走标量，**绝不把尾巴前移**。

### 10.3 `hd = 0 / m4 = 16` 的可验条件（c6 全满足）

`C-a kk%8==0`（kk=16）· `C-b cntq%8==0` · `C-c nhx>=16`（运行期）· `C-d t=qrow+cntq ⇒ t%8==0 ⇒ t*8%64==0`
⇒ c6 上 **头段 0 次标量写 / 主体一次 16-lane 整写 / 尾段 0 次**。
**回退规则（写死）**：C-a/C-b 任一不成立、或 `nhx < 16` ⇒ 不向量化；`rowPre` 假 ⇒ 逐字走父包老路。

### 10.4 `D=3` 为什么不进本门（不是漏掉）

`DD*4 = 12` 不是 2 的幂，而恒等表下 `sel[r] = hit` 本来就不需要除法 —— 需要除法的是**吃字节偏移表**的形态。
本仓 int32 向量算术只剩 `Adds` 可用（`Muls<int32>` v365 RE、int↔float `Cast` v371 RE、`CreateVecIndex`+`Muls<int32>` v640 RE，
§0.5 第 1 条）⇒ 12 除不掉 ⇒ 用恒等表 + `Adds` 才是唯一活路，而恒等表只对 `DD*4 == 8`（D=2）有意义（D=3 走老路，零风险）。

### 10.5 记账（`+3.85` 的前提 = 父包 `v1604` 在位）

| 价律 | 本包贡献 | 依据 |
|---|---|---|
| **GM 8.5 / UB 7.4** | `−118.4`（④16 次 `sel` 标量读）+ `−119`（①③ 已由父包交）⇒ 与父包合计 `530 → ~30` | 见 `HITSIDE.md` §2 |
| **GM 0.53 / UB 7.4**（悲观） | `−119` 那一半**与价律无关**（全是 UB 7.4 + 屏障 1.04）⇒ **本包在悲观价下仍为正** | 同上 |

**反证线（保留）**：c6 实测 `> 380 µs` ⇒ 整掩码路比分段路慢 ⇒ `+3.85` 方向反了，本包与 `HITSIDE.md` §2 一并作废。

### 10.6 🔴 门禁现状（**本包未通过，不许发**）

| 门 | 结果 |
|---|---|
| `_suite_vec` A 配置 | 编译 OK / 用例通过 |
| `_suite_vec` B 配置 | **编译失败**：B 的 shim 无 `Cast(LocalTensor<int64_t>, LocalTensor<int32_t>, …)` 加宽重载 |
| `_golden_cmp v1604 → v1607` | **编译失败**，同一个原因 |
| `_suite_cells` / `_suite_seg` / `bn=40` | 同上（都编 B/golden TU） |

⇒ 结论：**语义未证、不许发**。下一位（或下一轮的我）只需要做一件事：
**查 `v1231-idrow` L1395–1416 里 `sk.u0` / `sk.u1` 的真实 dtype**（本包沿用的 sink 两列是 `int64_t`），
若它在那一版是 `int32_t`，就把本包的落槽列也改成 int32（`Cast(int32←int32)` 天然匹配，两个 shim 都过），
或改成 `DataCopyPad(blockCount=1)` 的加宽形态（§0.8 第 1 条）。**改完后 6 门 + `bn=40` 必须全绿才算数。**
'''
io.open(D, 'w', encoding='utf-8', newline='\n').write(t + SEC)
b = io.open(D, 'rb').read()
print("NOTES.md -> %d B  CRLF=%d  md5=%s" % (len(b), b.count(b'\r\n'), hashlib.md5(b).hexdigest().upper()))
K = r"D:\cann_gcc_2026_mfg\ops\radius\v1607-rowvec\op_kernel\radius.cpp"
k = io.open(K, 'rb').read()
print("kernel   -> %d B  CRLF=%d  md5=%s" % (len(k), k.count(b'\r\n'), hashlib.md5(k).hexdigest().upper()))
print("RESULT: NOTES OK")
