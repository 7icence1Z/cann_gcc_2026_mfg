# -*- coding: utf-8 -*-
"""审计采纳项 ②③：造表 5.0 ns/项、S3 = 28.40。"""
import io

R = [
    ('handoff/ours/01_context/11_numbers_and_score_math.md',
     [(u'| S3 | c3 的"入口+造表"从 ~31 µs 降到 5 | c3 61.2 | 27.41 | |',
       u'| S3 | c3 的"入口+造表"从 ~31 µs 降到 5 | c3 61.2 | **28.40** | |')]),
    ('handoff/ours/01_context/12_measured_laws.md',
     [(u'## 定律 5 · 标量 `SetValue` 造表 ≈ 4.9 ns / 项 `[硬]`',
       u'## 定律 5 · 标量 `SetValue` 造表 ≈ 5.0 ns / 项 `[硬]`（真值 4.9–5.0，别引精确 4.9）'),
      (u'2048 × 2 × 4.9 ns ≈ 20 µs，自洽。**这是本项目唯一一个"可预算"的标量成本系数。**',
       u'2048 × 2 × 5.0 ns ≈ 20.5 µs，自洽。**这是本项目唯一一个"可预算"的标量成本系数。**'),
      (u'⇒ 用途：任何"每核 O(n) 次标量写"的提案，先用 4.9 ns 乘一遍。2048 项 = 10 µs = 半个 c1。',
       u'⇒ 用途：任何"每核 O(n) 次标量写"的提案，先用 5.0 ns 乘一遍。2048 项 ≈ 10.25 µs ≈ 半个 c1。')]),
]

for p, rs in R:
    s = io.open(p, encoding='utf-8').read()
    for a, b in rs:
        if b in s:
            print('skip', p, a[:24])
            continue
        assert a in s, 'NOT FOUND %s: %s' % (p, a[:40])
        s = s.replace(a, b, 1)
    io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
    print('ok  ', p)
