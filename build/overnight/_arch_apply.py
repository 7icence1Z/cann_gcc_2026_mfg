# -*- coding: utf-8 -*-
"""AGENTS.md 归档：把 8 个已作废/已被取代的块原样搬进 build/overnight/ARCHIVE_AGENTS_1118.md §9，
   正文只留一行指针（保留结论，去掉过程）。"""
import io

A = 'AGENTS.md'
R = 'build/overnight/ARCHIVE_AGENTS_1118.md'
t = io.open(A, encoding='utf-8', newline='').read()
lines = t.split('\n')

# (起点标记, 终点标记, 归档小节号, 替换成的一行/两行指针)
BLOCKS = [
    ('> # 🟡 2026-11-18 01:1x 两条解析结论', '> # ⚠️ 2026-11-18 01:22', '9.1',
     ['> # 🟡 2026-11-18 01:1x 两条解析结论（**已作废**，原文见 [`ARCHIVE_AGENTS_1118.md`](build/overnight/ARCHIVE_AGENTS_1118.md) §9.1）',
      '> 结论：`p = (1 + f₀)/2` 与"后缀族 `0.70` ⇔ `f₀ ≤ 0.40`"都是按"只对上批 0"写出来的，锚点尺已否；`0.70` 只是 `row1` 正确率（抽签量）的上界。']),
    ('> # ⚠️ 2026-11-18 01:22 自我更正', '> # 🔴🔴🔴 2026-11-18 01:01:32', '9.2',
     ['> # ⚠️ 2026-11-18 01:22 自我更正（原文见归档 §9.2）',
      '> 结论：**`p ≥ 0.5` 那条"恒等式"是假的**（它偷偷要求 `f = 1`）；正确的只有 `p ≥ f/2` 且 `p ≤ f + 1/160`，即 **`f ≤ 2p`**。']),
    ('> # 🔴🔴🔴 2026-11-18 01:01:32 最近 K', '> # 🔴🔴🔴 2026-11-18 00:31:32', '9.3',
     ['> # 🔴🔴🔴 2026-11-18 01:01:32 最近 K（原文见归档 §9.3）',
      '> **仍有效**：`0 ≤ g ≤ f ≤ 1 ⇒ p ≤ f ≤ 2p`；题面 L255「按扫描序取前 K、不按距离」在真机上成立。**已降级**：`0.325` 对"最近 K vs 扫描序前 K"零信息。']),
    ('> # 🔴🔴🔴 2026-11-18 00:31:32 照题面的闭窗', '> # 🔴🔴 2026-11-18 00:14', '9.4',
     ['> # 🔴🔴🔴 2026-11-18 00:31:32 照题面的闭窗（原文见归档 §9.4）',
      '> **仍有效**：`v202-faithful` 的 `0.16875` 与 `v151-closedby` 一字不差 ⇒ 读数是真的；**"闭窗 ≡ 全量扫"只在单批下成立**（§0.0c③）。⛔ 旧的"闭窗被硬界否掉"已废。']),
    ('> # 🔴🔴 2026-11-18 00:14 推翻', '**🔴 2026-11-18 00:00:25 第一炮已发', '9.5',
     ['> # 🔴🔴 2026-11-18 00:14 推翻"v202 链作废"的判决（原文见归档 §9.5）',
      '> **仍有效**：`B==1` 的 502 条上闭窗 ≡ 后缀 ≡ 全量扫，逐元素相同、零反例 ⇒ 任何实现正确的闭窗包**用例 1 必 Pass（构造性）**。']),
    ('### 0.2 夜间第 1 炮', '### 0.3 夜间第 4 炮', '9.6',
     ['### 0.2 夜间第 1 炮（v192 均分假设）—— **整节作废**，原文见归档 §9.6',
      '> "三个独立旧读数同时对上"是**跨炮配对**，不构成证据。均分假设至今**未被检验**，仍是空着的候选。']),
    ('### 0.3 夜间第 4 炮', '### 0.4 历史决定树', '9.7',
     ['### 0.3 夜间第 4 炮（v195 最近 K）—— **大部分作废**，原文见归档 §9.7',
      '> 仍有效一条：**`by > 1` 门控不是免死金牌**（分岔只在某查询命中数 `> k` 时发生）。"最近 K"在真机上仍未被干净检验。']),
    ('> 🔧 **2026-11-18 01:5x 仪器变更', '**现行的出炮依据只看三处**', '9.8',
     ['> 🔧 **仪器变更（唯一一次，原文见归档 §9.8）**：`tools/radius_ref.py` md5 `e7134eab…` → **`3a8af7ea…`**，',
      '> 新增 `window=wrap` 与两格 `wrap-attrlocal-global-scan` / `wrap-attrlocal-local-scan`；`WINDOWS` 未动，`--selftest` 25/25。']),
]

def find(start, end):
    i = next((k for k, l in enumerate(lines) if start in l), None)
    if i is None:
        raise SystemExit('MISS start: ' + start[:40])
    j = next((k for k, l in enumerate(lines) if end in l and k > i), None)
    if j is None:
        raise SystemExit('MISS end: ' + end[:40])
    return i, j

arch_parts = []
spans = []
for start, end, sec, _ptr in BLOCKS:
    i, j = find(start, end)
    body = '\n'.join(lines[i:j]).rstrip('\n')
    arch_parts.append('## §%s（原 `AGENTS.md` L%d–L%d，%d B，原样搬迁）\n\n%s\n' %
                      (sec, i + 1, j, len(body.encode('utf-8')), body))
    spans.append((i, j, _ptr))

# 先写归档（追加）
r = io.open(R, encoding='utf-8', newline='').read()
if '## §9.1' not in r:
    r = r.rstrip('\n') + '\n\n---\n\n# §9 2026-11-18 15:0x 从 `AGENTS.md` 迁出的 8 个已作废块（原样保留）\n\n' + '\n\n'.join(arch_parts)
    assert not [c for c in r if ord(c) < 0x20 and c not in '\n\t']
    io.open(R, 'w', encoding='utf-8', newline='\n').write(r)
    print('归档写入', R, len(r.encode('utf-8')), 'B')
else:
    print('归档已含 §9.1，跳过')

# 再从后往前替换
for i, j, ptr in sorted(spans, reverse=True):
    lines[i:j] = ptr

out = '\n'.join(lines)
assert not [c for c in out if ord(c) < 0x20 and c not in '\n\t']
io.open(A, 'w', encoding='utf-8', newline='\n').write(out)
print(A, '->', len(out.encode('utf-8')), 'B,', out.count('\n') + 1, '行')
