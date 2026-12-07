# -*- coding: utf-8 -*-
"""build/copack/probe_dbl.py —— 临时插桩：只数 `dblOn` 真假 + useHalo/f16s/al64/pfHit 分布。

纯计数（不测 cycle、不需要 A/B 校准）。包内文件只在本进程内改，调用方必须随后 restore 并核 md5。
用法：python -X utf8 -B build/copack/probe_dbl.py patch|restore
"""
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2587-copack', 'op_kernel', 'radius.cpp')
SAVE = os.path.join(ROOT, 'build', 'copack', '_merge', 'mine_trim.cpp')

DECL_ANCHOR = '// ========== [v2041] 任意 64 对齐长度'
DECL = (
    'static long long g_db_on = 0, g_db_off = 0, g_db_halo = 0, g_db_f16 = 0;\n'
    'static long long g_db_phit = 0, g_db_cell = 0, g_db_phit0 = 0;\n'
    'static long long g_db_al[33] = {0};\n'
    'struct DbDump { ~DbDump() { fprintf(stderr,\n'
    '    "DB on=%lld off=%lld cells=%lld halo=%lld f16=%lld pfhit=%lld\\n",\n'
    '    g_db_on, g_db_off, g_db_cell, g_db_halo, g_db_f16, g_db_phit);\n'
    '    fprintf(stderr, "DBAL");\n'
    '    for (int i = 0; i < 33; ++i) { if (g_db_al[i]) { fprintf(stderr, " %d:%lld", i * 64, g_db_al[i]); } }\n'
    '    fprintf(stderr, "\\n"); } } g_db_dump;\n'
    '\n')

HIT_OLD = 'const bool dblOn = (!useHalo) && (!f16s) && (al64 <= halfP);'
HIT_NEW = (
    'const bool dblOn = (!useHalo) && (!f16s) && (al64 <= halfP);\n'
    '            { __atomic_fetch_add(dblOn ? &g_db_on : &g_db_off, 1LL, __ATOMIC_RELAXED);\n'
    '              __atomic_fetch_add(&g_db_cell, 1LL, __ATOMIC_RELAXED);\n'
    '              if (useHalo) { __atomic_fetch_add(&g_db_halo, 1LL, __ATOMIC_RELAXED); }\n'
    '              if (f16s) { __atomic_fetch_add(&g_db_f16, 1LL, __ATOMIC_RELAXED); }\n'
    '              if (pfHit) { __atomic_fetch_add(&g_db_phit, 1LL, __ATOMIC_RELAXED); }\n'
    '              { int32_t ab = al64 >> 6; if (ab < 0) { ab = 0; } if (ab > 32) { ab = 32; }\n'
    '                __atomic_fetch_add(&g_db_al[ab], 1LL, __ATOMIC_RELAXED); } }')


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else 'patch'
    if mode == 'patch':
        with io.open(PKG, encoding='utf-8', newline='') as f:
            t = f.read()
        with io.open(SAVE, 'w', encoding='utf-8', newline='\n') as f:
            f.write(t)
        assert t.count(DECL_ANCHOR) == 1
        assert t.count(HIT_OLD) == 1, t.count(HIT_OLD)
        t = t.replace(DECL_ANCHOR, DECL + DECL_ANCHOR)
        t = t.replace(HIT_OLD, HIT_NEW)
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
