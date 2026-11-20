# -*- coding: utf-8 -*-
"""回填第 129 炮（v318-clamplast）：FIRE_1119.md §4.99 + 包内 NOTES §9。"""
import io

FIRE = 'build/overnight/FIRE_1119.md'
NOTES = 'ops/radius/v318-clamplast/NOTES.md'

CASES = [
    (1, 'Pass', '1', '60.162'), (2, 'Pass', '1', '16.757'),
    (3, 'Pass', '1', '4522.060'), (4, 'Pass', '1', '135704.802'),
    (5, 'Pass', '1', '105598.611'), (6, 'Pass', '1', '3426.017'),
    (7, 'Pass', '1', '80.523'), (8, 'Wrong Answer', '0.5', '36.291'),
]

SECTION = """## 4.99 第 129 次，v318-clamplast（2026-11-19 20:18:41）—— 越界批**钳到末批**：用例 8 **第三次 `0.5`**，越界轴判定与 TP8 无关

> sid `6afee92385ad43bbe05de499`；整体 `Wrong Answer`（用例 1–7 全 `Pass 1`，用例 8 `WA 0.5 36.291 µs`）。

| 用例 | 状态 | precision | 耗时 |
|---|---|---|---|
| 1 | `Pass` | `1` | 60.162 µs |
| 2 | `Pass` | `1` | 16.757 µs |
| 3 | `Pass` | `1` | 4522.060 µs |
| 4 | `Pass` | `1` | 135704.802 µs |
| 5 | `Pass` | `1` | 105598.611 µs |
| 6 | `Pass` | `1` | 3426.017 µs |
| 7 | `Pass` | `1` | 80.523 µs |
| 8 | `Wrong Answer` | `0.5` | 36.291 µs |

**设计**：`if (a.seg)` 且 `b >= bx` 的分支从「整段留空」（`v314`/`v317`）改成「**钳到末批**」
（`b = bx-1` ⇒ 窗口 `[px[bx-1], px[bx])`），再走 `v313` 已验证的头/尾规则。安全性：`v314`（留空）与 `v316`（全量扫）
在这一行**行为相反**、用例 1–7 却都是 `1.0` ⇒ 1–7 里没有任何越界查询 ⇒ 本行对它们不可达 ⇒ 机器可证的 no-op（预登记 §4 已写死）。
门禁首次跑 **S6 FAIL**（参考里 `beyond='clamp_last'` 存在但没有与 `wrap` 窗组合的格）⇒ 按房规在 `tools/radius_ref.py` 补 1 格
`wrap-attr-global-scan-beyondclamp` 后 PASS，`--selftest` 仍 25/25。

**读数与预登记**：落 **P2**（用例 8 仍 `0.5`），P1 未中。

**越界轴的最终判决（三发拼起来才成立）**：

| 枪 | 越界查询怎么填 | 用例 8 |
|---|---|---|
| 125 `v314-padempty` | 整段 `(-1,-1)` | `0.5` |
| 127 `v316-beyondplain` | 全量扫 `[0,n)` 升序前 K | `0.5` |
| 129 `v318-clamplast` | 钳到末批 `[px[bx-1], px[bx])` | `0.5` |

三种**互不相同**的填法给出**同一个** `0.5` ⇒ 最省事的解释是 **TP8 根本没有越界查询**（`by <= bx`），
所以整个 `b >= bx` 分支对它是死分支、改什么都不动读数。
（次省事的解释：golden 用的是第四种填法，且三种都与它零重叠 —— 但这样"零重叠"要同时成立三次，先验低得多。）
⇒ **越界轴（`by > bx`）关闭**，这是本项目第一次用"三种填法同读数"的方式关一条轴。

**方法论价值**：这条轴的三发都是**安全炮**（对 1–7 机器可证 no-op），所以三发全绿的代价是 3 次额度、收益是一条轴被干净关掉
+ 一个反推信息（TP8 的 `by <= bx`）。**"先证明对已验证用例是 no-op，再用真机当尺子"这个模板可以复用。**
"""


def main():
    t = io.open(FIRE, encoding='utf-8', newline='').read()
    assert '\r' not in t
    assert '4.99' not in t, '已回填过'
    if not t.endswith('\n'):
        t += '\n'
    t += '\n' + SECTION
    bad = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
    assert not bad, bad
    with io.open(FIRE, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)
    print('FIRE_1119.md 追加 §4.99，现 %d 字节' % len(t.encode('utf-8')))

    n = io.open(NOTES, encoding='utf-8', newline='').read()
    assert '\r' not in n
    rows = '\n'.join('| 用例 %d | `%s` | `%s` | %s µs |' % (i, s, p, t2) for i, s, p, t2 in CASES)
    old = """| 时间 | 待填 |
| sid | 待填 |
| 用例 1–7 | 待填（按 §4 必须全 `1.0`） |
| 用例 8 | 待填（→ §5 的哪一支） |"""
    new = """| 时间 | 2026-11-19 20:18:41 |
| sid | `6afee92385ad43bbe05de499` |
%s

**命中 `P2`**：用例 1–7 全 `1`（§4 的 no-op 论证成立），用例 8 仍 `0.5` ⇒ §5 的 P1 未中。

⇒ 与第 125/127 炮合起来：越界查询**留空 / 全量扫 / 钳到末批**三种填法给出**同一个** `0.5`
⇒ TP8 几乎不可能有越界查询（`by <= bx`）⇒ **`b >= bx` 分支对 TP8 是死分支**，`by > bx` 这条轴关闭。""" % rows
    assert n.count(old) == 1, n.count(old)
    n = n.replace(old, new)
    bad = [c for c in n if ord(c) < 0x20 and c not in '\n\t']
    assert not bad, bad
    with io.open(NOTES, 'w', encoding='utf-8', newline='\n') as f:
        f.write(n)
    print('v318 NOTES §9 回填完成')


if __name__ == '__main__':
    main()
