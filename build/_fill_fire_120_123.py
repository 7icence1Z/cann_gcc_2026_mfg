# -*- coding: utf-8 -*-
"""把第 120–123 炮追加进 build/overnight/FIRE_1119.md（§4.90–§4.93）。"""
import io

P = 'build/overnight/FIRE_1119.md'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r\n' not in t

TAIL = """## 4.90 第 120 次，v308-naivefull（11-19 18:41:41）—— 全量升序 `F` 读 `0.68125`，**与环绕序精确互补**

- SID `6afed26585ad43bbe02ed646`。TP1 **Pass** `47.964 µs`。TP2 **WA `0.68125`**（`10.690 µs`）。TP3–TP8 `Skipped`。台账 120/120。
- 设计：与第 119 炮唯一的差别是 `args_.seg = false` ⇒ 扫描序变成**全数组 `[0,n)` 升序**（池仍全部点，剔除仍全局 `j == i`）。
- **判决**：`r1(F) = 2p − 1 = 0.3625`。与第 119 炮的 `r1(L) = 0.6375` **相加恰好 `1`**。
- **这不是"配比"，是上界被取满**：`F` 与 `L` 池相同 ⇒ 填槽数相同；`t > 0` 时 `F` 是同一升序序列的真旋转
  ⇒ 逐槽 `[g=F[s]] + [g=L[s]] ≤ 1` ⇒ **`r1(F) + r1(L) ≤ E`**。实测取满 ⇒ **每个槽上 golden 的值只能是 `F[s]` 或 `L[s]`**。
  （更有力的推论：**任何第三个扫描起点都是循环移位，固定点数为 0** ⇒ "换起点"这整片假设空间被这一条排掉。）
- `E = 160`（`m = 20`、`K = 8`）口径下整数量：`r1(F) = 58`、`r1(L) = 102`、`58 + 102 = 160`、我们只填 `58` 槽。
  `58/8 = 7.25` 非整数 ⇒ 划分**不是按查询整段切的**。
- 本地验收：`verify_v308_naive_full.py` ⇒ `PASS`（488 个 (用例, 核数) 组合逐元素全等，用例 1 与 `v273` 逐元素全等）。
  [包内留档](../../ops/radius/v308-naivefull/NOTES.md)

## 4.91 第 121 次，v309-selfprobe（11-19 18:52:03）—— 每槽写 `(i,i)` 仍读 `0.5`：**golden 不含自身索引**

- SID `6afed4d385ad43bbe0340f85`。TP1 **Pass** `69.981 µs`。TP2 **WA `0.5`（精确）**（`18.070 µs`）。TP3–TP8 `Skipped`。台账 121/121。
- 设计：**每个槽**都写 `(i, i)`（不再区分命中与否）⇒ 只要 golden 的列表里出现查询自身的索引，就会读到 `p > 0.5`。
- **判决**：`p = 0.5` 精确 ⇒ `matched = E`，恰是"每槽只对上 `row0` 一个元素" ⇒ **`r1 = 0`**。
  而 `d2(i,i) = 0 ≤ r²` 恒成立 ⇒ 自配对本来必然是命中 ⇒ **golden 自己把 `j == i` 剔掉了**。
  ⇒ **用例 2 里 `ignore_same_index` 是开着的**（这条结束了"golden 也许没做自剔除"的悬案）。
- 本地验收：`verify_v309_self_probe.py` ⇒ `PASS`。
  [包内留档](../../ops/radius/v309-selfprobe/NOTES.md)

## 4.92 第 122 次，v310-batchlocal（11-19 19:11:26）—— 批段局部号只得 `+0.05`（= 8 槽 = 一个 `K`）

- SID `6afed95e85ad43bbe03d8220`。TP1 **Pass** `44.237 µs`。TP2 **WA `0.84375`**（`13.100 µs`）。TP3–TP8 `Skipped`。台账 122/122。
- 设计：`v307` + 本批段 `[xb, px[b+1])` 的命中在**局部号** `j − xb` 下写出（`off = (pass == 0 && probe) ? xb : 0`）。
- **判决**：`r1 = 0.6875` = `0.6375 + 0.05` ⇒ 只多 `8` 槽 = `E = 160` 口径下**正好一个 `K`**。
  ⇒ 「批内局部号」只在**一个查询的整段**上成立（或 8 处零散巧合），**不是系统性规则**
  ⇒ 头部不是局部号；也解释了为什么"全量改局部号"（第 4/119 炮那条线）一直没收益。
- 本地验收：`verify_v310_batchlocal.py` ⇒ `PASS`（填充 `5560/23660`，局部号分支 `888`）。
  [包内留档](../../ops/radius/v310-batchlocal/NOTES.md)

## 4.93 第 123 次，v311-xbatch（11-19 19:17:56）—— 起点改由 `ptr_x` 查批 ⇒ 掉到 `0.50625`

- SID `6afedae485ad43bbe0409ad2`。TP1 **Pass** `48.601 µs`。TP2 **WA `0.50625`**（`10.653 µs`）。TP3–TP8 `Skipped`。台账 123/123。
- 设计：`v307` + 查批号的源数组从 `py` 换成 `px`（起点 = `px[b]`，`b` 由 `px` 查）。
- **判决**：`r1 = 0.0125 = 1/80` ⇒ 只有 `2` 槽对上（`E = 160` 口径），离第 119 炮的 `102` 差分。
  ⇒ **`F`/`L` 的划分不是按批号整段切的**，批号也不是从 `ptr_x` 查的。这个候选干净出局。
- 本地验收：`verify_v311_xbatch.py` ⇒ `PASS`（488 组合，填充 `6268/23660`，起点非 0 的查询 `1604`）。
  [包内留档](../../ops/radius/v311-xbatch/NOTES.md)
"""

add = TAIL
assert t.rstrip().endswith('NOTES.md)'), t[-80:]
if not t.endswith('\n'):
    t += '\n'
t += '\n' + add
assert '\r\n' not in t
bad = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
assert not bad, bad
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('FIRE lines =', len(t.splitlines()))
