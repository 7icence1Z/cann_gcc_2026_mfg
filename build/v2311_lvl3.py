# -*- coding: utf-8 -*-
"""把 v2311 的重跑从 2 级（1x1 → 2x2）扩到 3 级（1 → 2x2 → 4x4 片）。
片内子格数 = 8/nSX x 5/nSY，总子格数恒 40（1 级）-> 16 片 x 2 = 32。
只在截断时才升级，因此常态（均匀数据）仍然 pass0 一趟、零开销。
"""
import io

PKG = r'ops/radius/v2311-flat-narrow/op_kernel/radius.cpp'
GEN = r'build/v2311_mk.py'

OLD = ("    for (int32_t pass = 0; pass < 2; ++pass) {\n"
       "    const int32_t nSX = (pass == 0) ? 1 : 2;\n"
       "    const int32_t nSY = (pass == 0) ? 1 : 2;\n")
NEW = ("    for (int32_t pass = 0; pass < 3; ++pass) {\n"
       "    const int32_t nSX = 1 << pass, nSY = 1 << pass;   // 1 -> 2 -> 4 片\n")

for p in (PKG, GEN):
    s = io.open(p, encoding='utf-8', newline='').read()
    if p.endswith('.cpp'):
        assert s.count(OLD) == 1, s.count(OLD)
        s = s.replace(OLD, NEW)
        tail = "    if (pass == 0) { over = false; }   // 只有还会重跑才清；pass1 的 over 必须留到投票\n"
        tail2 = "    if (pass < 2) { over = false; }   // 还会重跑才清；最后一级的 over 必须留到投票\n"
        assert s.count(tail) == 1
        s = s.replace(tail, tail2)
    else:
        a = ("    '    for (int32_t pass = 0; pass < 2; ++pass) {\\n'\n"
             "    '    const int32_t nSX = (pass == 0) ? 1 : 2;\\n'\n"
             "    '    const int32_t nSY = (pass == 0) ? 1 : 2;\\n'\n")
        b = ("    '    for (int32_t pass = 0; pass < 3; ++pass) {\\n'\n"
             "    '    const int32_t nSX = 1 << pass, nSY = 1 << pass;   // 1 -> 2 -> 4 片\\n'\n")
        assert s.count(a) == 1, s.count(a)
        s = s.replace(a, b)
        t = "    '    if (pass == 0) { over = false; }   // 只有还会重跑才清；pass1 的 over 必须留到投票\\n'\n"
        t2 = "    '    if (pass < 2) { over = false; }   // 还会重跑才清；最后一级的 over 必须留到投票\\n'\n"
        assert s.count(t) == 1, s.count(t)
        s = s.replace(t, t2)
    io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
    print('patched', p)
