# -*- coding: utf-8 -*-
"""收尾修：SHOTS/LEDGER 的现状指针、LEDGER 的判题误解、v276/v277 的"待填"标题。"""
import io
import os

ROOT = r'D:\cann_gcc_2026_mfg'

OLD_PTR = ('> 现状只看三处：[`AGENTS.md`](../AGENTS.md) 顶部 🟢 块 · '
           '[`build/anchor/ANCHOR_REPORT.md`](../build/anchor/ANCHOR_REPORT.md) §13–§15 · '
           '[`build/shotlog.tsv`](../build/shotlog.tsv)。')
NEW_PTR = ('> 现状只看三处：[`AGENTS.md`](../AGENTS.md) 顶部 🆕 块（11-19）· '
           '[`build/overnight/FIRE_1119.md`](../build/overnight/FIRE_1119.md)（11-19 逐炮）· '
           '[`build/shotlog.tsv`](../build/shotlog.tsv)。\n'
           '> ⚠️ [`build/anchor/ANCHOR_REPORT.md`](../build/anchor/ANCHOR_REPORT.md) **已降级**：'
           '锚点尺（`v255`–`v271`）判定为**不可裁决**，那份报告只作现场记录，不许再当模型来源引用。')

OLD_JUDGE = ('判题：`gcc_2026_mfg` 的 04 点云计算：Radius。逐用例判，**任何一个用例非 Pass 后面全部 Skipped**，')
NEW_JUDGE = ('判题：`gcc_2026_mfg` 的 04 点云计算：Radius。逐用例判。\n'
             '> ⚠️ **2026-11-19 更正**：旧说法「任何一个用例非 Pass ⇒ 后面全部 `Skipped`」**是错的** —— '
             '8 个用例每次都跑完，`Skipped` 只是首败之后各列的**显示标记**\n'
             '> （用户 11-18 17:5x 平台实证：`v267` 停在 TP5、`v249` 停在 TP6，而两者 TP2 都是 WA）。'
             '反过来那条仍成立：**用例 2 不过时 TP3–8 的读数拿不回来**。')

JOBS = [
    ('ops/radius/SHOTS.md', [(OLD_PTR, NEW_PTR)]),
    ('ops/radius/LEDGER.md', [(OLD_PTR, NEW_PTR), (OLD_JUDGE, NEW_JUDGE)]),
    ('ops/radius/v276-zzprobe/NOTES.md', [('## §5 真机读数（待填，第 49 炮）',
                                           '## §5 真机读数（第 49 炮，已回填 —— 见 §6）')]),
    ('ops/radius/v277-row0minus/NOTES.md', [('## §5 真机读数（待填，第 50 炮）',
                                             '## §5 真机读数（第 50 炮，已回填）')]),
]

for rel, reps in JOBS:
    p = os.path.join(ROOT, rel.replace('/', os.sep))
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        t = f.read()
    assert '\r' not in t, rel
    before = len(t.encode('utf-8'))
    for a, b in reps:
        n = t.count(a)
        assert n == 1, '%s: 锚点命中 %d 次 -> %s' % (rel, n, a[:60])
        t = t.replace(a, b)
    bad = [c for c in t if ord(c) < 0x20 and c != '\n']
    assert not bad, (rel, bad[:5])
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)
    print('%-38s %6d -> %6d B' % (rel, before, len(t.encode('utf-8'))))
