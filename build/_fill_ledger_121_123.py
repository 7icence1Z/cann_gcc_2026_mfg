# -*- coding: utf-8 -*-
"""把第 121/122/123 炮的三要素回填进各自包的 NOTES.md §8。"""
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def rd(p):
    t = io.open(p, encoding='utf-8', newline='').read()
    assert '\r\n' not in t, p
    return t


def wr(p, t):
    assert '\r\n' not in t and not [c for c in t if ord(c) < 0x20 and c not in '\n\t'], p
    io.open(p, 'w', encoding='utf-8', newline='\n').write(t)


# ---- v309 ----
p = os.path.join(ROOT, 'ops/radius/v309-selfprobe/NOTES.md')
t = rd(p)
old = """## §8 台账

- **炮号：121**，变体 **`v309-selfprobe`**
- 发射时刻：待填
- sid：待填
- 用例 1：待填
- 用例 2：待填"""
new = """## §8 台账

- **炮号：121**，变体 **`v309-selfprobe`**
- sid：`6afed4d385ad43bbe0340f85`
- 用例 1：**Pass** `69.981 µs`
- 用例 2：**WA**，`precision = 0.5`（**精确**），`18.070 µs`；`r1 = 2p − 1 = 0`
- 用例 3–8：`Skipped`（首败后的显示标记）
- **判决**：每槽都写 `(i, i)` 仍读 `0.5` ⇒ `matched = E` ⇒ 每槽只对上 `row0` 一个元素
  ⇒ **golden 的 `row1` 在任何槽上都不等于 `i`**。而 `d2(i,i) = 0 ≤ r²` 恒成立
  ⇒ **用例 2 的 `ignore_same_index` 在 golden 里是开着的**（golden 自己就剔了 `j == i`）。"""
assert t.count(old) == 1, 'v309 §8 锚点'
wr(p, t.replace(old, new))

# ---- v310 / v311（同一张表） ----
TBL = """| 炮号 | {no}（待回填） |
| 提交 sid | 待回填 |
| 用例 1 | 待回填 |
| 用例 2 | 待回填 |"""

v310_new = """| 炮号 | 122 |
| 提交 sid | `6afed95e85ad43bbe03d8220` |
| 用例 1 | **Pass** `44.237 µs` |
| 用例 2 | **WA** `0.84375`（`13.100 µs`）⇒ `r1 = 0.6875` |
| 判决 | `r1` 比第 119 炮（`0.6375`）**只多 `0.05`**。在 `E = 160` 口径下正好 `8` 槽 = **一个 `K`**
⇒ 「批段局部号」只在一个查询的整段上成立（或 8 处零散巧合），**不是系统性规则**
⇒ 头部不是「批内局部号」，全量改局部号没有收益。 |"""

v311_new = """| 炮号 | 123 |
| 提交 sid | `6afedae485ad43bbe0409ad2` |
| 用例 1 | **Pass** `48.601 µs` |
| 用例 2 | **WA** `0.50625`（`10.653 µs`）⇒ `r1 = 0.0125` |
| 判决 | `r1 = 1/80` ⇒ `E = 160` 口径下只有 `2` 槽对上，离第 119 炮的 `102` 差分
⇒ **`F`/`L` 的划分不是按批号整段切的**，批号也不是从 `ptr_x` 查出来的（本炮的候选被否） |"""

for pkg, no, new in (('v310-batchlocal', '122', v310_new), ('v311-xbatch', '123', v311_new)):
    p = os.path.join(ROOT, 'ops/radius/%s/NOTES.md' % pkg)
    t = rd(p)
    old = TBL.format(no=no)
    assert t.count(old) == 1, (pkg, '§8 表锚点')
    wr(p, t.replace(old, new))
    print('filled', pkg)
print('done')
