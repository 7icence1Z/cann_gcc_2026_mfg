# -*- coding: utf-8 -*-
"""收尾订正：AGENTS 🆕 块降级为历史截面 · CONTRACT.md 时效行 · DOCS_INDEX 的 SHOTS 行。"""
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


def sub1(t, old, new, tag):
    assert t.count(old) == 1, "锚点不唯一/缺失: %s (%d)" % (tag, t.count(old))
    return t.replace(old, new)


# 1) AGENTS.md：把 11-19 00:3x 的 🆕 块明确降级为历史截面
p = 'AGENTS.md'
t = rd(p)
t = sub1(t,
         '## 0. 一句话现状（**2026-11-19 00:3x 更新** —— 先读下面 🆕 块；🟢 绿块已归档、结论作废）',
         '## 0. 一句话现状（**2026-11-19 19:3x 破局更新** —— 先读下面 🚀 块；🆕/🟢 块都是历史截面、结论已废）',
         'AGENTS 标题')
t = sub1(t,
         '> # 🆕🆕 2026-11-19 00:3x **现状（最先读这一块）**',
         '> # 🕘 2026-11-19 00:3x **历史截面（已被顶部 🚀 块取代，别再当现状读）**',
         'AGENTS 🆕 标题')
wr(p, t)
print('AGENTS.md 历史标记完成')

# 2) CONTRACT.md：§7 状态叙述的时效行
p = 'ops/radius/CONTRACT.md'
t = rd(p)
t = sub1(t,
         '>   **全部已被 111 炮取代**（`v115` 的 `0.70` 是**当时那一炮的抽签**，不是天花板）；2026-11-19 15:5x 已终局停炮，结算见 [`SETTLE_1119.md`](../../build/overnight/SETTLE_1119.md)。',
         '>   **全部已作废**（`v115` 的 `0.70` 是**当时那一炮的抽签**，不是天花板）。\n'
         '>   **且 2026-11-19 19:29 第 124 炮 `v313-headfirst` 已让用例 2 与用例 3 同时读到 `precision = 1`（Pass）**，用例 4 读 `0.996575`\n'
         '>   ⇒ 本文件 §7 起"用例 2 卡在 0.70 / 12 格最好 0.70"这类叙述整段只能当历史读，**语义正本见 [`BREAKTHROUGH_1119.md`](../../build/overnight/BREAKTHROUGH_1119.md)**。',
         'CONTRACT 时效行')
t = sub1(t,
         '> 现状只看：[`build/overnight/SETTLE_1119.md`](../../build/overnight/SETTLE_1119.md)（停炮结算）· [`AGENTS.md`](../../AGENTS.md) 顶部 🆕 块（11-19）· [`build/overnight/FIRE_1119.md`](../../build/overnight/FIRE_1119.md) · [`build/shotlog.tsv`](../../build/shotlog.tsv)。',
         '> 现状只看：[`build/overnight/BREAKTHROUGH_1119.md`](../../build/overnight/BREAKTHROUGH_1119.md)（语义正本）· [`AGENTS.md`](../../AGENTS.md) 顶部 🚀 块 · [`build/overnight/FIRE_1119.md`](../../build/overnight/FIRE_1119.md) · [`build/shotlog.tsv`](../../build/shotlog.tsv)。\n'
         '> ⛔ [`SETTLE_1119.md`](../../build/overnight/SETTLE_1119.md) 的"分辨率定理 / 终局停炮"**已撤销**（只对 `v273` 之前的包成立），只作存档。',
         'CONTRACT 依据行')
wr(p, t)
print('CONTRACT.md 时效行完成')

# 3) DOCS_INDEX.md：SHOTS.md 那一行的炮数
p = 'build/DOCS_INDEX.md'
t = rd(p)
t = sub1(t,
         '（现 **111 炮**全量表，到 `v298` 11-19 15:44；`python tools/shots.py table --md` 会**就地重写**该块）',
         '（现 **124 炮**全量表，到 `v313-headfirst` 11-19 19:29；`python tools/shots.py table --md` 会**就地重写**该块）',
         'DOCS_INDEX SHOTS 行')
wr(p, t)
print('DOCS_INDEX.md SHOTS 行完成')
