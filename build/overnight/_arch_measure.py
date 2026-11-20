# -*- coding: utf-8 -*-
"""量 AGENTS.md 里各"已作废"块的字节数，供归档决策。"""
import io

t = io.open('AGENTS.md', encoding='utf-8', newline='').read()
lines = t.split('\n')

def span(start_marker, end_marker):
    i = next((k for k, l in enumerate(lines) if start_marker in l), None)
    j = next((k for k, l in enumerate(lines) if end_marker in l and k > i), None) if i is not None else None
    if i is None:
        return None
    return i, j

CAND = [
    ('> # 🔴🔴🔴 2026-11-18 01:01:32 最近 K', '> # 🔴🔴🔴 2026-11-18 00:31:32'),
    ('> # 🔴🔴🔴 2026-11-18 00:31:32 照题面的闭窗', '> # 🔴🔴 2026-11-18 00:14'),
    ('> # 🔴🔴 2026-11-18 00:14 推翻', '**🔴 2026-11-18 00:00:25 第一炮已发'),
    ('> # 🟡 2026-11-18 01:1x 两条解析结论', '> # ⚠️ 2026-11-18 01:22'),
    ('> # ⚠️ 2026-11-18 01:22 自我更正', '> # 🔴🔴🔴 2026-11-18 01:01:32'),
    ('### 0.2 夜间第 1 炮', '### 0.3 夜间第 4 炮'),
    ('### 0.3 夜间第 4 炮', '### 0.4 历史决定树'),
    ('> 🔧 **2026-11-18 01:5x 仪器变更', '**现行的出炮依据只看三处**'),
]
tot = 0
for s, e in CAND:
    r = span(s, e)
    if not r:
        print('MISS', s[:40])
        continue
    i, j = r
    b = len(('\n'.join(lines[i:j])).encode('utf-8'))
    tot += b
    print('%6d B  L%d–L%d  %s' % (b, i + 1, j, s[:44]))
print('---- 可归档合计 %d B；AGENTS.md 现 %d B，归档后约 %d B' %
      (tot, len(t.encode('utf-8')), len(t.encode('utf-8')) - tot))
