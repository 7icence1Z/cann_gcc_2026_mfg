# -*- coding: utf-8 -*-
"""CONTRACT.md 时效声明更新：指针从已归档的绿块 / 锚点尺报告，改到 🆕 块 + FIRE_1119。"""
import io
import os

ROOT = r'D:\cann_gcc_2026_mfg'
P = os.path.join(ROOT, 'ops', 'radius', 'CONTRACT.md')

A0 = '> 📌 **时效声明（2026-11-18 14:1x 加；正文未改）**'
A1 = '> 文档索引：[`build/DOCS_INDEX.md`](../../build/DOCS_INDEX.md)。'

NEW = """\
> 📌 **时效声明（2026-11-19 00:3x 更新；§1–§6 正文未改）**
> 本卡分两种内容，**待遇不同**：
> - **§1–§6 的契约转写** —— **仍然有效**，它是把题面 20 条落成可检验行为的正本（冲突时以题面 `data/statements.md` 为准）。
> - **`§7` 起的"状态 / 读数 / 最佳交付物"** —— **截至 2026-11-17 10:2x（17 炮）**，其中
>   "用例 2 卡在 `0.70`"、"`v115-suffixlocal` 是最佳交付物"、"12 格全试最好 `0.70`"、"`Σy = 1830` 槽"
>   **全部已被 94 炮取代**（`v115` 的 `0.70` 是**当时那一炮的抽签**，不是天花板）。
> 现状只看：[`AGENTS.md`](../../AGENTS.md) 顶部 🆕 块（11-19）· [`build/overnight/FIRE_1119.md`](../../build/overnight/FIRE_1119.md) · [`build/shotlog.tsv`](../../build/shotlog.tsv)。
> ⚠️ [`build/anchor/ANCHOR_REPORT.md`](../../build/anchor/ANCHOR_REPORT.md) **已降级**：锚点尺（`v255`–`v271`，17 炮）判定为**不可裁决**，
> 那份报告只作现场记录，**不许再当模型来源引用**；死槽形状一律不许用（除 `0.85E` 这个总量）。
> ⚠️ **`i − py[b]` 不是"已被干净否掉"**：`v256` 的 `0.0125` 与 `py[0] = 0` **不能同时为真**，见 `AGENTS.md` 🆕 块 §二。
> 文档索引：[`build/DOCS_INDEX.md`](../../build/DOCS_INDEX.md)·全仓文档体检 [`build/audit/DOC_AUDIT_1119.md`](../../build/audit/DOC_AUDIT_1119.md)。
"""

with io.open(P, 'r', encoding='utf-8', newline='') as f:
    txt = f.read()
assert '\r' not in txt
i0 = txt.index(A0)
i1 = txt.index(A1) + len(A1)
old = txt[i0:i1]
assert len(old) < 2000, len(old)
txt = txt[:i0] + NEW.rstrip('\n') + txt[i1:]
assert '🟢 块' not in txt or txt.count('ANCHOR_REPORT') >= 1
bad = [c for c in txt if ord(c) < 0x20 and c != '\n']
assert not bad
with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(txt)
print('CONTRACT.md 时效声明  %d -> %d B' % (len(old.encode('utf-8')), len(NEW.encode('utf-8'))))
print('  残留 "🟢 块" 引用: %d 处' % txt.count('🟢 块'))
