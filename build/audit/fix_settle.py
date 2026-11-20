# -*- coding: utf-8 -*-
"""Patch SETTLE_1119.md: correct case-1 counts, fix relative links; fix ut218 link."""
import io

P = 'build/overnight/SETTLE_1119.md'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r' not in t
n = 0

def rep(old, new):
    global t, n
    assert old in t, old[:60]
    t = t.replace(old, new, 1)
    n += 1

# --- 1) case-1 计数订正（台账实测） ---
rep('> **一句话**：用例 1 稳定 Pass；用例 2 从未到 `1.0`。',
    '> **一句话**：用例 1 稳定 Pass（最近 **26 发连续** Pass）；用例 2 从未到 `1.0`。')

rep('| 用例 1 | **111 发里全部 Pass**（36–56 µs；`tbest ≈ 9.2 µs` ⇒ 约 4×） |',
    '| 用例 1 | **96 Pass / 11 WA / 2 编译错 / 2 TLE**（共 111）；**最近 26 发连续 Pass**；'
    '11-19 这一批 38.5–56.1 µs；`tbest ≈ 9.2 µs` ⇒ 约 4× |')

rep('| `out` 形状 `(2, E)`、行主序、`slot = i*k`（全局号） | **正确** | 用例 1 的 `precision = 1.0`（111 发全 Pass）把整条 host/tiling/写回路径钉死 |',
    '| `out` 形状 `(2, E)`、行主序、`slot = i*k`（全局号） | **正确** | 用例 1 的 `precision = 1.0`（**96/111** 命中、最近 26 发连续 Pass）把整条 host/tiling/写回路径钉死 |')

# --- 2) 相对链接订正 ---
rep('[`build/ut218/REPORT.md`](build/ut218/REPORT.md)',
    '[`build/ut218/REPORT.md`](../ut218/REPORT.md)')
rep('[`ops/radius/v296-ptrxtail/NOTES.md`](v296-ptrxtail/NOTES.md)',
    '[`ops/radius/v296-ptrxtail/NOTES.md`](../../ops/radius/v296-ptrxtail/NOTES.md)')

io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('SETTLE patched', n, 'edits; bytes', len(t.encode('utf-8')))

# --- 3) ut218 里的回指链接 ---
P2 = 'build/ut218/REPORT.md'
t2 = io.open(P2, encoding='utf-8', newline='').read()
assert '](SETTLE_1119.md)' in t2
t2 = t2.replace('](SETTLE_1119.md)', '](../overnight/SETTLE_1119.md)')
io.open(P2, 'w', encoding='utf-8', newline='\n').write(t2)
print('ut218 link fixed; CR', t2.count('\r'))
