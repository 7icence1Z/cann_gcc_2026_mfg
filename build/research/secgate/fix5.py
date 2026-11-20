# -*- coding: utf-8 -*-
import io

p = 'build/research/secgate/mk_notes.py'
s = io.open(p, encoding='utf-8', newline='').read()

fixes = []

fixes.append((
    "`Cast(CAST_NONE)` 不冲次正规、`2400 cycle/chunk` 的固定开销",
    "`Cast(CAST_NONE)` 不冲次正规、每 chunk 的 API 固定开销"))

fixes.append((
    "w('* **若任务书对**：c3/c5/c6 拿到门，按 §3.2 的 `0.012 + f` 走。')",
    "w('* **若任务书对**：c3/c5/c6 拿到门，按 §3.2 的 `0.23 + 0.77 f` 走（押注 0.45 ⇒ f≈0.29）。')"))

for a, b in fixes:
    n = s.count(a)
    print('x%d  %s' % (n, a[:60]))
    if n != 1:
        raise SystemExit('MISS: ' + a[:80])
    s = s.replace(a, b)

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('ok')
