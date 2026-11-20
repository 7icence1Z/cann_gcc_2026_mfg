# -*- coding: utf-8 -*-
"""AGENTS.md：把第 150 炮那一行改成新设计（五处退回已证形态 + 新 md5）。预算守卫 65230 B。"""
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
P = r'D:\cann_gcc_2026_mfg\AGENTS.md'
t = io.open(P, encoding='utf-8', newline='').read()
before = len(t.encode('utf-8'))
assert '\r' not in t

REPL = [
    ('> **并发主线（2026-11-20 04:05 重排）**：', '> **并发主线**：'),
    ("""> - **第 150 炮 = `v350-noprobe1`**（05:55:00 已武装，md5 `C23A613B…`，91402 B，门禁 PASS + 向量段真编译 `rc=0`）：只摘 `RadiusGridScan` 里
>   **进函数就无条件跑**的「探针 1」整块（46 行，含两次 `GatherMask`），其余逐字不动。靶 **c3 / c4 / c5 / c6**。""",
     """> - **第 150 炮 `v350-noprobe1`**（05:55 已武装，md5 `954F6F2C…`，91188 B，门禁 PASS + 真编译 `rc=0`）：网格臂里**所有无背书用法**退回已证形态
>   （删探针 1 / 删独立 `mk32` 句柄 / 删"清掩码位"改**取出时逐槽跳过**）⇒ 此后唯一无背书项 = `GatherMask` 的 `dst≠src0`。"""),
]
for old, new in REPL:
    n = t.count(old)
    assert n == 1, '锚点命中 %d 次: %r' % (n, old[:50])
    t = t.replace(old, new)

assert '\r' not in t
assert not [c for c in t if ord(c) < 0x20 and c not in '\n\t']
after = len(t.encode('utf-8'))
assert after <= 65230, '超预算: %d B' % after
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('AGENTS.md %d -> %d (delta %+d) headroom %d' % (before, after, after - before, 65244 - after))
