# -*- coding: utf-8 -*-
import io

p = 'build/research/secgate/mk_notes.py'
s = io.open(p, encoding='utf-8', newline='').read()

fixes = []

# 1) B1 / B2 阈值与 §4.1 对齐
fixes.append((
    "w('| **B1** | c3/c5/c6 里 ≥1 格 `∈ [0.70, 0.90]` | 门**开得太多**（命中稠密，`f` 接近 1）或扫了两遍 |",
    "w('| **B1** | c3/c5/c6 里 ≥1 格 `∈ [0.70, 0.95]` | 门**开得太多**（命中稠密：`f > 0.61`，模型甲）或扫了两遍 |"))
fixes.append((
    "w('| **B2** | c3/c5/c6 里 ≥1 格 `> 0.90`（几乎没动） |",
    "w('| **B2** | c3/c5/c6 里 ≥1 格 `>= 0.95`（几乎没动 / 变慢） |"))

# 2) 5.1 的 +1~2% 改成模型甲的数
fixes.append((
    "w('| 门没开够 | 该格时间 ≈ `t_old` 且**不是** B2(b) | 门恒开时 `t_new = t_old + 门控成本`（+1~2%），不会更快也不会慢很多 |')",
    "w('| 门没开够 | 该格时间 ≈ `t_old` 且**不是** B2(b) | 门恒开 ⇒ `t_new ≈ 1.23 × t_old`（复核照做 + 向量臂 0.23）；门全关 ⇒ `0.23 × t_old` |')"))

for a, b in fixes:
    n = s.count(a)
    print('x%d  %s' % (n, a[:50]))
    if n != 1:
        raise SystemExit('MISS: ' + a[:80])
    s = s.replace(a, b)

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('ok')
