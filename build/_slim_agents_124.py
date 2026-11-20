# -*- coding: utf-8 -*-
"""AGENTS.md 超预算（65536 B）后的归档手术：把 §0 里四个**已作废**的历史块
移进 build/overnight/ARCHIVE_AGENTS_1119.md §B，原处留一行指针。
（项目既定做法：历史块移到 overnight/ARCHIVE_AGENTS_*.md。）"""
import io


def rd(p):
    t = io.open(p, encoding='utf-8', newline='').read()
    assert '\r\n' not in t, p
    return t


def wr(p, t):
    assert '\r\n' not in t, p
    bad = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
    assert not bad, (p, bad)
    io.open(p, 'w', encoding='utf-8', newline='\n').write(t)


P = 'AGENTS.md'
t = rd(P)
print('before: %d bytes, %d lines' % (len(t.encode('utf-8')), len(t.splitlines())))

BLOCKS = [
    ('> # 🔵🔵🔵 2026-11-18 01:5x', '> # 🔴🔴🔴 2026-11-18 16:2x'),
    ('> # 🔴🔴🔴 2026-11-18 16:2x', '> # 🔴 2026-11-18 17:1x'),
    ('> # 🟢🟢🟢 2026-11-18 14:5x', '> # 🧾 2026-11-18 13:5x'),
    ('# 🟣 19:5x 反证轮', '# 🕐 2026-11-18 10:06'),
]

moved = []
anchor_i = None
for s, e in BLOCKS:
    i = t.index(s)
    j = t.index(e, i)
    assert j > i
    if anchor_i is None:
        anchor_i = i
    moved.append(t[i:j])
    t = t[:i] + t[j:]
    print('  cut %-28s %6d B' % (s[:28], len(moved[-1].encode('utf-8'))))

POINTER = """    > **🧳 2026-11-19 19:5x 已把 §0 里四个**已作废**的历史块移入归档**（🔵 11-18 01:5x 模型更正 /
    > 🔴🔴🔴 16:2x 全量复盘 / 🟢🟢🟢 14:5x 死区几何 / 🟣 19:5x 反证轮）。
    > 原文逐字保留在 [`build/overnight/ARCHIVE_AGENTS_1119.md`](build/overnight/ARCHIVE_AGENTS_1119.md) §B。
    > 移入原因：本文件超过工作区注入预算（65536 B），尾部会被静默截断 ⇒ 只留**仍然有效**的结论在这里：
    > ① **活槽总量 `0.85E`**（`v255` 单发）；② **`m₂ = 20`**（`v258` + `v264` 反解）；
    > ③ **`K` 零证据**（只知 `K ∈ {4,8,12,…}`），禁止当已知量；
    > ④ 上面 🚀 块（第 124 炮）之后，`row0`/`row1`/窗/剔除这些"整轴关闭"的结论**一律以 🚀 块为准**。

"""
t = t[:anchor_i] + POINTER + t[anchor_i:]

# 追加到归档
A = 'build/overnight/ARCHIVE_AGENTS_1119.md'
a = rd(A)
if not a.endswith('\n'):
    a += '\n'
a += """
---

# §B 2026-11-19 19:5x 从 `AGENTS.md` §0 移出的四个历史块（逐字保留，**均已作废**）

> 移出原因：`AGENTS.md` 超过工作区注入预算（65536 B）⇒ 尾部被截断。移出只为瘦身，**内容一字未改**。
> 这里的四块在移出前就已经被标注为"作废 / 只读 / 降级"，不要据它们推新包。

""" + '\n'.join(b.rstrip('\n') + '\n' for b in moved)
wr(A, a)
wr(P, t)
print('after : %d bytes, %d lines' % (len(t.encode('utf-8')), len(t.splitlines())))
print('archive: %d bytes' % len(a.encode('utf-8')))
