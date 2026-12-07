# -*- coding: utf-8 -*-
# 一次性改 `build/v2085_gate/gate_v2085_c6.py` 的父包引用：v2083-us4-slim → v2072-t11-combo
import io
import pathlib

p = pathlib.Path(__file__).resolve().parent / 'gate_v2085_c6.py'
s = p.read_text(encoding='utf-8')
reps = [
    ("PKG_PARENT = os.path.join(ROOT, 'ops', 'radius', 'v2083-us4-slim')",
     "PKG_PARENT = os.path.join(ROOT, 'ops', 'radius', 'v2072-t11-combo')"),
    ('#   A = mode 1  **父包 v2083** 的同一条直呼（唯一差别 = B1/TB 两个常量）⇒ 证"只改这一段"',
     '#   A = mode 1  **父包 v2072** 的同一条直呼（唯一差别 = B1/TB 两个常量）⇒ 证"只改这一段"'),
    ("miss = [x for x in ('v2083-us4-slim', 'sid: 未发', '预登记判据') if x not in t]",
     "miss = [x for x in ('v2072-t11-combo', 'sid: 未发', '预登记判据') if x not in t]"),
    ('  A = 父包 v2083 的同一条直呼（唯一差别 = B1/TB 两个常量）',
     '  A = 父包 v2072 的同一条直呼（唯一差别 = B1/TB 两个常量）'),
]
for a, b in reps:
    if s.count(a) != 1:
        raise SystemExit('未找到唯一匹配: %r (%d)' % (a, s.count(a)))
    s = s.replace(a, b)
with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
    f.write(s)
print('gate 父包引用已改为 v2072-t11-combo')
