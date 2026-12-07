# -*- coding: utf-8 -*-
"""一次性诊断：判定 `RadiusUbDirect` 在本地到底跑没跑（不写进 NOTES，只用来校正读数）。

做法 = **单臂剪除对照**：把 `RadiusUbDirect` 的第一行改成 `if (true) { return false; }`
（对父包和本包各做一份，都放在 `build/v1989_arms/` 的 scratch 包里，**不动 ops/ 里的任何包**），
再看 `gath/gmsk` 有没有变化：
  · 剪掉后计数不变 ⇒ 该臂没跑；
  · 剪掉后计数变了  ⇒ 该臂在跑（差值就是它自己的计数）。
"""
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v1989_gmask_lib as L   # noqa: E402

ROOT = L.ROOT
ARMS = L.ARMS_DIR


def scratch(pkg, name):
    """把 pkg 的 kernel 复制成 scratch 包（只把 UbDirect 的首行闸改成恒 false）。"""
    src = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    with io.open(src, encoding='utf-8') as f:
        s = f.read()
    old = '    if (DD != 2) { return false; }\n    if (FP16) { return false; }'
    assert old in s, pkg
    s = s.replace(old, '    if (DD != 2) { return false; }\n'
                       '    if (true) { return false; }   // DIAG: 剪掉 UbDirect\n'
                       '    if (FP16) { return false; }', 1)
    d = os.path.join(ARMS, name, 'op_kernel')
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, 'radius.cpp')
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)
    return os.path.relpath(os.path.join(ARMS, name), os.path.join(ROOT, 'ops', 'radius')).replace('\\', '/')


PKGS = [('v1989-gmask-all8', 'diag_noub_ours'), ('v1987-all8-newrecord', 'diag_noub_parent')]
ROWS = [('ub-n777-k10', 777, 40, 2, 10, 6.0, 2, 1),
        ('ub-n4099-k10', 4099, 40, 2, 10, 6.0, 2, 1),
        ('ub-n8191-k10', 8191, 40, 2, 10, 6.0, 2, 40)]

L.make_drv()
pairs = [(pkg, scratch(pkg, nm)) for pkg, nm in PKGS]
exes = {}
for pkg, rel in pairs:
    exes[pkg + '#full'] = L.compose(pkg, True, 'FULL_%s' % pkg.replace('-', '_'))
    exes[pkg + '#noub'] = L.compose(rel, True, 'NOUB_%s' % pkg.replace('-', '_'))

print('== UbDirect 剪臂对照（gath/gmsk）==')
for (name, n, m, d, k, r, mode, bn) in ROWS:
    c = L.case(name, n, m, d, k, r, 'f32')
    line = '  %-16s bn=%-3d' % (name, bn)
    for pkg, _rel in pairs:
        for kind in ('#full', '#noub'):
            out = os.path.join(L.OUTD, 'D.%s.%s.%s.txt' % (name, bn, kind.strip('#')))
            raw, err = L.runm(exes[pkg + kind], c, out, bn, mode)
            ct = L.counts(err) or {}
            line += ' | %s%s g=%s m=%s' % ('父' if 'parent' in pkg else '本',
                                           'full' if kind == '#full' else 'nob',
                                           ct.get('gath'), ct.get('gmsk'))
    print(line)
