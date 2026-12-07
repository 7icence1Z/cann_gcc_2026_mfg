# -*- coding: utf-8 -*-
"""build/copack/probe_nsl.py —— 临时插桩：数「池进入 RadiusSortPoolG 之前是否 j 严格升序」+ nsl 分布。

用法：python -X utf8 -B build/copack/probe_nsl.py patch|restore
包内文件只在本进程内改，调用方必须随后 restore 并用 md5 核对。
"""
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2587-copack', 'op_kernel', 'radius.cpp')
SAVE = os.path.join(ROOT, 'build', 'copack', '_merge', 'mine_trim.cpp')

DECL_ANCHOR = '// ========== [v2041] 任意 64 对齐长度'
DECL = (
    'static long long g_pm_call = 0, g_pm_n1 = 0, g_pm_n2 = 0, g_pm_n3 = 0, g_pm_nm = 0,\n'
    '                 g_pm_bad = 0, g_pm_lane = 0;\n'
    'struct PmDump { ~PmDump() { fprintf(stderr,\n'
    '    "PM call=%lld n1=%lld n2=%lld n3=%lld nm=%lld bad=%lld lane=%lld\\n",\n'
    '    g_pm_call, g_pm_n1, g_pm_n2, g_pm_n3, g_pm_nm, g_pm_bad, g_pm_lane); } } g_pm_dump;\n'
    '\n')

CALL_OLD = 'if (spOK && (!useHalo)) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }'
CALL_NEW = (
    'if (spOK && (!useHalo)) {\n'
    '                __atomic_fetch_add(&g_pm_call, 1LL, __ATOMIC_RELAXED);\n'
    '                if (nsl == 1) { __atomic_fetch_add(&g_pm_n1, 1LL, __ATOMIC_RELAXED); }\n'
    '                else if (nsl == 2) { __atomic_fetch_add(&g_pm_n2, 1LL, __ATOMIC_RELAXED); }\n'
    '                else if (nsl == 3) { __atomic_fetch_add(&g_pm_n3, 1LL, __ATOMIC_RELAXED); }\n'
    '                else { __atomic_fetch_add(&g_pm_nm, 1LL, __ATOMIC_RELAXED); }\n'
    '                { int32_t pv = -1; int32_t bd = 0; long long kk2 = 0;\n'
    '                  for (uint32_t k2 = 0; k2 < al; ++k2) {\n'
    '                    const float v2 = u.ppj.GetValue(k2);\n'
    '                    if (v2 < 0.0f) { break; }\n'
    '                    const int32_t i2 = (int32_t)v2;\n'
    '                    if (i2 <= pv) { bd = 1; break; }\n'
    '                    pv = i2; ++kk2; }\n'
    '                  __atomic_fetch_add(&g_pm_lane, kk2, __ATOMIC_RELAXED);\n'
    '                  if (bd) { __atomic_fetch_add(&g_pm_bad, 1LL, __ATOMIC_RELAXED); } }\n'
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
        t = t.replace(DECL_ANCHOR, DECL + DECL_ANCHOR)
        t = t.replace(CALL_OLD, CALL_NEW)
        with io.open(PKG, 'w', encoding='utf-8', newline='\n') as f:
            f.write(t)
        print('patched', len(t))
    else:
        with io.open(SAVE, encoding='utf-8', newline='') as f:
            t = f.read()
        with io.open(PKG, 'w', encoding='utf-8', newline='\n') as f:
            f.write(t)
        print('restored', len(t))


if __name__ == '__main__':
    main()
