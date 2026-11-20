# -*- coding: utf-8 -*-
"""给三处引用「v169 ⇒ row0 159/159」的旧文档加事后更正横幅（不改历史正文）。"""
import io

BAN = ('> ⚠️ **2026-11-18 14:1x 事后更正（只更正这句的口径，不改本文任何读数）**\n'
       '> 本文引用的「`v169` ⇒ `row0` 命中 `159/159`、缺口全在 `row1`」**已作废**。\n'
       '> 锚点尺实测：`row0 = i` 只在 **85%** 的槽上成立（死区 = 连续带 `[0.35m, 0.50m)`），\n'
       '> 带外 `row0 = i` 100% 对得上，带内**既不是 `i` 也不是 `i − py[b]`**（成因未定）。\n'
       '> ⇒ 缺口是「**位置 15%** + **`row1` 语义**」两项，不是一个。见 [`build/anchor/ANCHOR_REPORT.md`]'
       '(build/anchor/ANCHOR_REPORT.md) §13–§15。\n'
       '\n')

TARGETS = [
    'ops/radius/v236-dgeneric/NOTES.md',
    'ops/radius/v245-strictlt/NOTES.md',
    'build/theorysolo/REPORT.md',
]

for P in TARGETS:
    with io.open(P, encoding='utf-8', newline='') as f:
        t = f.read()
    assert '\r\n' not in t, P
    assert BAN not in t, P + ' already patched'
    lines = t.split('\n')
    idx = next(i for i, l in enumerate(lines) if l.startswith('# '))
    # 跳过紧随标题的空行，把横幅贴在标题之后
    j = idx + 1
    while j < len(lines) and lines[j].strip() == '':
        j += 1
    new = '\n'.join(lines[:j]) + '\n' + BAN + '\n'.join(lines[j:])
    with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
        f.write(new)
    with io.open(P, encoding='utf-8', newline='') as f:
        back = f.read()
    assert '\r\n' not in back, P
    bad = [c for c in back if ord(c) < 0x20 and c not in '\n\t']
    assert not bad, (P, bad[:5])
    print('OK  %-40s +%d B' % (P, len(new.encode('utf-8')) - len(t.encode('utf-8'))))
