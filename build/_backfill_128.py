# -*- coding: utf-8 -*-
"""回填第 128 炮（v317-singlex）：FIRE_1119.md §4.98 + 包内 NOTES §9。"""
import io

FIRE = 'build/overnight/FIRE_1119.md'
NOTES = 'ops/radius/v317-singlex/NOTES.md'

CASES = [
    (1, 'Pass', '1', '59.898'), (2, 'Pass', '1', '17.353'),
    (3, 'Pass', '1', '4423.595'), (4, 'Pass', '1', '135026.827'),
    (5, 'Pass', '1', '105274.180'), (6, 'Pass', '1', '3392.611'),
    (7, 'Pass', '1', '81.531'), (8, 'Wrong Answer', '0.5', '36.844'),
]

SECTION = """## 4.98 第 128 次，v317-singlex（2026-11-19 20:14:56）—— `bx == 1` 也走批结构：用例 8 **仍 `0.5`**，换来一条决定性的排除

> sid `6afee84285ad43bbe05c52b2`；整体 `Wrong Answer`（用例 1–7 全 `Pass 1`，用例 8 `WA 0.5 36.844 µs`）。

| 用例 | 状态 | precision | 耗时 |
|---|---|---|---|
| 1 | `Pass` | `1` | 59.898 µs |
| 2 | `Pass` | `1` | 17.353 µs |
| 3 | `Pass` | `1` | 4423.595 µs |
| 4 | `Pass` | `1` | 135026.827 µs |
| 5 | `Pass` | `1` | 105274.180 µs |
| 6 | `Pass` | `1` | 3392.611 µs |
| 7 | `Pass` | `1` | 81.531 µs |
| 8 | `Wrong Answer` | `0.5` | 36.844 µs |

**设计**：`args_.seg` 的门从 `bx > 1` 放宽到 `bx > 1 || by > 1`。`bx == 1` 时 v314 把整个批结构短路
⇒ 落进"不存在的 x 批"（`b >= bx`）的查询被当普通查询填满；本炮让它们按题面 L279「`bx > 1` 且 `b < bx` 才扫」
自然闭合到**整段 `(-1,-1)`**。**用例 1（`bx = by = 1`）两个条件都假 ⇒ `seg` 仍关 ⇒ 构造性不动；
用例 2–7（`bx ≥ 2`）第一项已真 ⇒ 门值不变 ⇒ 也不动**（机器可证的单变量）。

**本地证据（这一发有仪器）**：`build/covermatrix` 的 178 条矩阵含 131 条 `bx != by`
（旧 519 条 `bx == by` 是 519/519，这一维本地从未覆盖）。`--seg-assign` 注入对照：
`(a.bx > 1)` ⇒ `case0117` `FAIL got 2 want -1`；`(a.bx > 1 || a.by > 1)` ⇒ `PASS`。
全矩阵 **140 → 144** pass，**修好 4 条（`case0010/0117/0123/0168`，全是 `bx == 1 && by > 1`）、回归 0 条**。

**读数与预登记**：`P1`（→ `1`）未命中，落 **`P2`**：用例 8 仍 `0.5` ⇒ **`bx == 1` 这条轴关闭**
（这一发与第 127 炮不同，分支**确实可达**：`seg` 真开、`b >= bx` 可真、写值也真的变了）。

**这一发真正的收获（下一炮的地基）**：把 125/127/128 三发的越界分支行为对齐看 ——

| 枪 | 越界查询（`b >= bx`）怎么填 | 用例 1–7 | 用例 8 |
|---|---|---|---|
| 125 `v314` | **整段空** `(-1,-1)` | 全 `1` | `0.5` |
| 127 `v316` | **全量扫** `[0,n)` 升序前 K | 全 `1` | `0.5` |

两版在这一行**行为完全相反**，用例 1–7 却都是 `1.0` ⇒ **1–7 里没有任何越界查询**
⇒ `b >= bx` 那个 `else` 对它们**不可达**，**改成任何东西都是机器可证的 no-op**。
反过来说：golden 对越界查询**既不是"空"**（否则 v314 该 `1`）、**也不是"全量"**（否则 v316 该 `1`）
⇒ 只剩第三支：**钳到末批** `b = bx-1`（AGENTS §0.1 的起点公式表里点过名，但只在 TP2 上测过起点）。

⇒ 第 129 炮 = `v318-clamplast`，预登记见 `ops/radius/v318-clamplast/NOTES.md` §5。
"""


def main():
    t = io.open(FIRE, encoding='utf-8', newline='').read()
    assert '\r' not in t
    assert '4.98' not in t, '已回填过'
    if not t.endswith('\n'):
        t += '\n'
    t += '\n' + SECTION
    bad = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
    assert not bad, bad
    with io.open(FIRE, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)
    print('FIRE_1119.md 追加 §4.98，现 %d 字节' % len(t.encode('utf-8')))

    n = io.open(NOTES, encoding='utf-8', newline='').read()
    assert '\r' not in n
    rows = '\n'.join('| 用例 %d | `%s` | `%s` | %s µs |' % (i, s, p, t2) for i, s, p, t2 in CASES)
    old = """| 时间 | 待填 |
| sid | 待填 |
| 用例 1 | 待填（必须 Pass） |
| 用例 2–7 | 待填（必须全 1.0） |
| 用例 8 | 待填（→ §5 的哪一支） |"""
    new = """| 时间 | 2026-11-19 20:14:56 |
| sid | `6afee84285ad43bbe05c52b2` |
%s

**命中 `P2`**：用例 1–7 全 `1`（§6 第 1 条自检通过 ⇒ 单变量成立、构造性安全成立），
用例 8 仍 `0.5` ⇒ **`bx == 1` 轴关闭**（本发分支确实可达，不是第 127 炮那种"不可达"）。
⇒ 下一发按 §6 第 3 条走"越界查询的另一种填法"，但先看 `v318-clamplast` 的读数：
两版相反读数已经证明 **1–7 没有越界查询**，所以改那个 `else` 对它们是 no-op。""" % rows
    assert n.count(old) == 1, n.count(old)
    n = n.replace(old, new)
    bad = [c for c in n if ord(c) < 0x20 and c not in '\n\t']
    assert not bad, bad
    with io.open(NOTES, 'w', encoding='utf-8', newline='\n') as f:
        f.write(n)
    print('v317 NOTES §9 回填完成')


if __name__ == '__main__':
    main()
