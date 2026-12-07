# -*- coding: utf-8 -*-
"""build/copack/probe_nsl2.py —— 第二次插桩：量 al / 真实 lane / 段内升序 / 段间空隙。

python -X utf8 -B build/copack/probe_nsl2.py patch|restore
"""
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2587-copack', 'op_kernel', 'radius.cpp')
SAVE = os.path.join(ROOT, 'build', 'copack', '_merge', 'mine_trim.cpp')

DECL_ANCHOR = '// ========== [v2041] 任意 64 对齐长度'
DECL = (
    'static long long g_p2_call = 0, g_p2_al = 0, g_p2_almx = 0, g_p2_real = 0,\n'
    '                 g_p2_inv = 0, g_p2_gap = 0, g_p2_almx2 = 0;\n'
    'struct P2Dump { ~P2Dump() { fprintf(stderr,\n'
    '    "P2 call=%lld alsum=%lld almax=%lld real=%lld inv=%lld gap=%lld\\n",\n'
    '    g_p2_call, g_p2_al, g_p2_almx, g_p2_real, g_p2_inv, g_p2_gap); } } g_p2_dump;\n'
    '\n')

CALL_OLD = 'if (spOK && (!useHalo)) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }'
CALL_NEW = (
    'if (spOK && (!useHalo)) {\n'
    '                __atomic_fetch_add(&g_p2_call, 1LL, __ATOMIC_RELAXED);\n'
    '                __atomic_fetch_add(&g_p2_al, (long long)al, __ATOMIC_RELAXED);\n'
    '                if ((long long)al > g_p2_almx) { g_p2_almx = (long long)al; }\n'
    '                { int32_t pv = -1, gapp = 0, invn = 0; long long rn = 0;\n'
    '                  for (uint32_t k2 = 0; k2 < al; ++k2) {\n'
    '                    const float v2 = u.ppj.GetValue(k2);\n'
    '                    if (v2 < 0.0f) { ++gapp; continue; }\n'
    '                    const int32_t i2 = (int32_t)v2;\n'
    '                    if (pv >= 0 && i2 <= pv) { ++invn; }\n'
    '                    pv = i2; ++rn; }\n'
    '                  __atomic_fetch_add(&g_p2_real, rn, __ATOMIC_RELAXED);\n'
    '                  __atomic_fetch_add(&g_p2_inv, (long long)invn, __ATOMIC_RELAXED);\n'
    '                  __atomic_fetch_add(&g_p2_gap, (long long)gapp, __ATOMIC_RELAXED); }\n'
    '                RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8);\n'
    '            }')


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else 'patch'
    if mode == 'patch':
        with io.open(PKG, encoding='utf-8', newline='') as f:
            t = f.read()
        with io.open(SAVE, 'w', encoding='utf-8', newline='\n') as f:
            f.write(t)
        assert t.count(DECL_ANCHOR) == 1
        assert t.count(CALL_OLD) == 1, t.count(CALL_OLD)
        t = t.replace(DECL_ANCHOR, DECL + DECL_ANCHOR).replace(CALL_OLD, CALL_NEW)
        with io.open(PKG, 'w', encoding='utf-8', newline='\n') as f:
            f.write(t)
        print('patched')
    else:
        with io.open(SAVE, encoding='utf-8', newline='') as f:
            t = f.read()
        with io.open(PKG, 'w', encoding='utf-8', newline='\n') as f:
            f.write(t)
        print('restored')


if __name__ == '__main__':
    main()
