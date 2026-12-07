# -*- coding: utf-8 -*-
"""nhxprobe：在判题拓扑 bn=40 下量 `nhx`（每查询实际命中数）—— 仓库第一号缺口。

只读 + 只计数，不改包本体、不改任何 build/ 既有脚本。
锚点（`v2335-us4-fma/op_kernel/radius.cpp`）：
  L5235  `const int32_t nhx = (int32_t)nhv[tq];`   ← spOK 臂
  L5264  `const int32_t nhx = (int32_t)nh;`        ← 非 spOK 臂
  L5147  `const int32_t w = nb * as;`             ← 批入口 / nb 上界
  L5221  `Duplicate(u.dd, -1.0f, (uint32_t)w);`   ← spOK 臂是否进入
用法：python -X utf8 -B build/nhxprobe.py [包名]
"""
import io
import os
import subprocess
import sys
import time
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402

ab = RS.ab
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2335-us4-fma'
BN = 40

_NAMES = ('g_nh_cnt', 'g_nh_sum', 'g_nh_max', 'g_nh_zero', 'g_nh_full',
          'g_nh2_cnt', 'g_nh2_sum', 'g_nh2_max', 'g_nh2_zero', 'g_nh2_full',
          'g_nh_nbmax', 'g_nh_nbatch', 'g_nh_nspok')
DECL3 = RS.DECL + ''.join('static long long %s = 0;\n' % n for n in _NAMES)

DUMP3 = RS.DUMP + (
    '\nnamespace { struct NhxDump { ~NhxDump() {\n'
    '    fprintf(stderr, "NH cnt=%lld sum=%lld max=%lld zero=%lld full=%lld '
    'nh2cnt=%lld nh2sum=%lld nh2max=%lld nh2zero=%lld nh2full=%lld '
    'nbmax=%lld nbatch=%lld nspok=%lld\\n",\n'
    '        g_nh_cnt, g_nh_sum, g_nh_max, g_nh_zero, g_nh_full,\n'
    '        g_nh2_cnt, g_nh2_sum, g_nh2_max, g_nh2_zero, g_nh2_full,\n'
    '        g_nh_nbmax, g_nh_nbatch, g_nh_nspok);\n'
    '} } g_nhx_dump; }\n')

_A1 = ('const int32_t nhx = (int32_t)nhv[tq];',
       'const int32_t nhx = (int32_t)nhv[tq];\n'
       '                            { long long _x = (long long)nhx;\n'
       '                              __atomic_fetch_add(&g_nh_cnt, 1, __ATOMIC_RELAXED);\n'
       '                              __atomic_fetch_add(&g_nh_sum, _x, __ATOMIC_RELAXED);\n'
       '                              if (_x == 0) { __atomic_fetch_add(&g_nh_zero, 1, __ATOMIC_RELAXED); }\n'
       '                              if (nhx >= (int32_t)kk) { __atomic_fetch_add(&g_nh_full, 1, __ATOMIC_RELAXED); }\n'
       '                              long long _m = g_nh_max;\n'
       '                              while (_x > _m && !__atomic_compare_exchange_n(&g_nh_max, &_m, _x, false,\n'
       '                                     __ATOMIC_RELAXED, __ATOMIC_RELAXED)) {} }')

_A2 = ('const int32_t nhx = (int32_t)nh;',
       'const int32_t nhx = (int32_t)nh;\n'
       '                    { long long _x = (long long)nhx;\n'
       '                      __atomic_fetch_add(&g_nh2_cnt, 1, __ATOMIC_RELAXED);\n'
       '                      __atomic_fetch_add(&g_nh2_sum, _x, __ATOMIC_RELAXED);\n'
       '                      if (_x == 0) { __atomic_fetch_add(&g_nh2_zero, 1, __ATOMIC_RELAXED); }\n'
       '                      if (nhx >= (int32_t)kk) { __atomic_fetch_add(&g_nh2_full, 1, __ATOMIC_RELAXED); }\n'
       '                      long long _m = g_nh2_max;\n'
       '                      while (_x > _m && !__atomic_compare_exchange_n(&g_nh2_max, &_m, _x, false,\n'
       '                             __ATOMIC_RELAXED, __ATOMIC_RELAXED)) {} }')

_NB = ('const int32_t w = nb * as;',
       '{ __atomic_fetch_add(&g_nh_nbatch, 1, __ATOMIC_RELAXED);\n'
       '                    long long _m = g_nh_nbmax;\n'
       '                    while ((long long)nb > _m && !__atomic_compare_exchange_n(&g_nh_nbmax, &_m, (long long)nb, false,\n'
       '                           __ATOMIC_RELAXED, __ATOMIC_RELAXED)) {} }\n'
       '                    const int32_t w = nb * as;')

_SP = ('Duplicate(u.dd, -1.0f, (uint32_t)w);',
       '__atomic_fetch_add(&g_nh_nspok, 1, __ATOMIC_RELAXED);\n'
       '                        Duplicate(u.dd, -1.0f, (uint32_t)w);')

INJ3 = RS.INJ + [_A1, _A2, _NB, _SP]

CASES = [
    ('c4-n24025-m7585-k64-f32',  24025,  7585, 2, 64, 6.0, 'f32', 0, False),
    ('c6-n5184-m15232-k17-f32',   5184, 15232, 2, 17, 6.0, 'f32', 0, False),
    ('c6-n4096-m15232-k31-f32',   4096, 15232, 2, 31, 6.0, 'f32', 0, False),
    ('c3-n16384-m346-k64-f16',   16384,   346, 2, 64, 6.0, 'f16', 0, False),
    ('c5-n61440-m1515-k64-f16',  61440,  1515, 3, 64, 6.0, 'f16', 0, False),
]


def build_exe(pkg):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in INJ3:
        n = core.count(old)
        assert n == 1, '插桩锚点命中 %d 次: %s' % (n, old[:70])
        core = core.replace(old, new)
    parts = [
        '// auto (build/nhxprobe.py)  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECL3, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', RS.SHIMBASE, RS.SHIMTXT,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, RS.RUNTIME, drv + DUMP3,
    ]
    tag = '_nhx_' + pkg
    tu = os.path.join(RS.OUTD, '_tu%s.cpp' % tag)
    exe = os.path.join(RS.OUTD, '_%s.exe' % tag)
    os.makedirs(RS.OUTD, exist_ok=True)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    t0 = time.monotonic()
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败')
    return exe, time.monotonic() - t0, tu


def main():
    exe, cdt, tu = build_exe(PKG)
    print('=' * 132)
    print('[nhxprobe] %s   bn=%d   编译 %.1f s   TU=%s' % (PKG, BN, cdt, tu))
    print('=' * 132)
    for (name, n, m, d, k, r, dt, ign, same) in CASES:
        c = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                       seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                       same=same, bx=1, by=1, half=400)[1]
        out = os.path.join(RS.OUTD, 'nhx_%s.txt' % name)
        raw, err = ab.run(exe, c, out, BN)
        if raw is None:
            print('%-28s CRASH %s' % (name, (err or '')[-140:]))
            continue
        ok, msg, det = RS.cmp_gold(raw, c)
        st = {}
        for ln in (err or '').split('\n'):
            if ln.startswith('NH '):
                for it in ln[3:].split():
                    kv = it.split('=', 1)
                    if len(kv) == 2:
                        try:
                            st[kv[0]] = int(kv[1])
                        except ValueError:
                            pass
        pa = RS.parse_all(err)
        print('-' * 132)
        print('%-28s %s' % (name, 'PASS' if ok else 'FAIL'))
        print('   批入口 nbatch=%-6d  spOK臂进入 nspok=%-6d  nb上界=%-3d   (m=%d)'
              % (st.get('nbatch', 0), st.get('nspok', 0), st.get('nbmax', 0), m))
        print('   spOK臂 nhx: cnt=%-6d mean=%-7.2f max=%-4d zero=%-5d >=k=%-5d'
              % (st.get('cnt', 0), (st.get('sum', 0) / st['cnt'] if st.get('cnt') else 0.0),
                 st.get('max', 0), st.get('zero', 0), st.get('full', 0)))
        print('   非spOK臂 nhx: cnt=%-6d mean=%-7.2f max=%-4d zero=%-5d >=k=%-5d'
              % (st.get('nh2cnt', 0), (st.get('nh2sum', 0) / st['nh2cnt'] if st.get('nh2cnt') else 0.0),
                 st.get('nh2max', 0), st.get('nh2zero', 0), st.get('nh2full', 0)))
        print('   计数: ' + '  '.join('%s=%s' % (kk, pa[kk]) for kk in sorted(pa)))
        if not ok:
            print('   DIFF %s %s' % (msg, det))
    print('-' * 132)


if __name__ == '__main__':
    main()
