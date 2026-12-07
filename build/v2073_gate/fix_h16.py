# -*- coding: utf-8 -*-
"""把两条护栏用例的 `h16exp` 由 1 改成 0（它们走 float 链，half CompareScalar 计数恒 0）。"""
P = 'build/v2073_gate/gate_v2073_c3.py'
t = open(P, encoding='utf-8').read()
pairs = [
    ("('c3-k16-d3-n18432',    18432,  920, 3, 16, 0.063, 1, 0, 0, 0, -1, 0, 1),",
     "('c3-k16-d3-n18432',    18432,  920, 3, 16, 0.063, 1, 0, 0, 0, -1, 0, 0),"),
    ("('c3-k16-r0001-n18432', 18432,  800, 2, 16, 0.001, 1, 0, 0, 0, -1, 0, 1),",
     "('c3-k16-r0001-n18432', 18432,  800, 2, 16, 0.001, 1, 0, 0, 0, -1, 0, 0),"),
]
for a, b in pairs:
    assert t.count(a) == 1, a
    t = t.replace(a, b)
open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('patched 2 cases')
