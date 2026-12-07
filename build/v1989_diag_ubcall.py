# -*- coding: utf-8 -*-
"""一次性诊断 2：`RadiusUbDirect` 是"没被调用"还是"被调用但 decline"。

做法 = **提前 return true**（什么都不写）：若该臂真被调用，输出必然少写一片 ⇒ 与 full 版**不同**；
若没被调用，输出逐字节相同。父包/本包各做一份 scratch 副本（不动 `ops/` 里的包）。
"""
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v1989_gmask_lib as L   # noqa: E402

ROOT = L.ROOT
ARMS = L.ARMS_DIR


def scratch(pkg, name):
    src = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    with io.open(src, encoding='utf-8') as f:
        s = f.read()
    old = '    if (DD != 2) { return false; }\n    if (FP16) { return false; }'
    assert old in s, pkg
    s = s.replace(old, '    if (DD != 2) { return false; }\n'
                       '    if (true) { return true; }   // DIAG: 宣称命中却什么都不写\n'
                       '    if (FP16) { return false; }', 1)
    d = os.path.join(ARMS, name, 'op_kernel')
    os.makedirs(d, exist_ok=True)
    with io.open(os.path.join(d, 'radius.cpp'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)
    return os.path.relpath(os.path.join(ARMS, name), os.path.join(ROOT, 'ops', 'radius')).replace('\\', '/')


PKGS = [('v1989-gmask-all8', 'diag_early_ours'), ('v1987-all8-newrecord', 'diag_early_parent')]
ROWS = [('ub-n777-k10', 777, 40, 2, 10, 6.0, 2, 1),
        ('ub-n8191-k10', 8191, 40, 2, 10, 6.0, 2, 40)]

L.make_drv()
print('== UbDirect 提前 return true 对照 ==')
for pkg, nm in PKGS:
    rel = scratch(pkg, nm)
    tag = pkg.replace('-', '_')
    e_full = L.compose(pkg, True, 'EF_%s' % tag)
    e_early = L.compose(rel, True, 'EE_%s' % tag)
    for (name, n, m, d, k, r, mode, bn) in ROWS:
        c = L.case(name, n, m, d, k, r, 'f32')
        o1 = os.path.join(L.OUTD, 'E1.%s.%s.txt' % (tag, name))
        o2 = os.path.join(L.OUTD, 'E2.%s.%s.txt' % (tag, name))
        r1, e1 = L.runm(e_full, c, o1, bn, mode)
        r2, e2 = L.runm(e_early, c, o2, bn, mode)
        same = (r1 == r2)
        c1, c2 = L.counts(e1) or {}, L.counts(e2) or {}
        print('  %-16s %-22s bn=%-3d full(g=%s m=%s) early(g=%s m=%s) 输出%s'
              % (pkg, name, bn, c1.get('gath'), c1.get('gmsk'),
                 c2.get('gath'), c2.get('gmsk'), '相同 ⇒ 臂未被调用' if same else '不同 ⇒ 臂被调用'))
