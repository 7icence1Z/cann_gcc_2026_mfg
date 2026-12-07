# -*- coding: utf-8 -*-
"""v2327 · c5 几何摸底探针（只插桩，不改包）：Gs / 格数 / used / al64 / T / SyncAll 次数。

用法：python -B build/v2327_c5geo.py [包名]
"""
import io
import os
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402
import subprocess

ab = RS.ab
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2324-csr-qbatch'
BN = 40

FIELDS = [
    ('cells', '阶段 5 进过 while 的格数（qn>0）'),
    ('qn', 'Σ qn（= 本核 Stage-5 查询数之和，40 核加总应 ≈ m）'),
    ('used', 'Σ used（对齐前的真实候选点数）'),
    ('real', 'Σ real'),
    ('al64', 'Σ al64'),
    ('a256', 'al64<=256 的格数'),
    ('a512', 'al64<=512 的格数'),
    ('a1k', 'al64<=1024 的格数'),
    ('a2k', 'al64<=2048 的格数'),
    ('aov', 'al64>2048 的格数'),
    ('alo', 'al64 最小值(记第一个)'),
    ('ahi', 'al64 最大值'),
    ('batch', 'Stage-5 批数'),
    ('nbsum', 'Σnb（= 批内查询总数）'),
    ('nb1', 'nb==1 的批数'),
    ('s1', 'syncAll #1'),
    ('s1b', 'syncAll #1b'),
    ('s2', 'syncAll #2'),
    ('s2b', 'syncAll #2b'),
    ('s3', 'syncAll #3'),
    ('s4', 'syncAll #4'),
    ('s5', 'syncAll #5'),
    ('s6', 'syncAll #6'),
    ('gx', '网格 x'), ('gy', '网格 y'), ('gz', '网格 z'),
    ('spn', 'spNmax 排序池校准上限'), ('spc', 'spCal'), ('spok', '走 spOK 池排序的格数'),
    ('qsar', '没走 spOK 的格数（qsArm 或标量回退）'),
]

DECL = RS.DECL + 'static long long ' + ', '.join('g_' + k for k, _ in FIELDS) + ';\n'
for k, _ in FIELDS:
    pass

DUMP = RS.DUMP + ('\nnamespace { struct V2327GeoDump { ~V2327GeoDump() {\n'
                  '    fprintf(stderr, "GB ' + ' '.join('%s=%%lld' % k for k, _ in FIELDS) + '\\n",\n'
                  '        ' + ', '.join('g_' + k for k, _ in FIELDS) + ');\n'
                  '} } g_v2327_geo_dump; }\n')

A_CELL = 'const int32_t al64 = (used + 63) & ~63;'
A_CELL_NEW = (A_CELL + '\n'
              '        __atomic_fetch_add(&g_cells, 1, __ATOMIC_RELAXED);\n'
              '        __atomic_fetch_add(&g_qn, (long long)qn, __ATOMIC_RELAXED);\n'
              '        __atomic_fetch_add(&g_used, (long long)used, __ATOMIC_RELAXED);\n'
              '        __atomic_fetch_add(&g_real, (long long)real, __ATOMIC_RELAXED);\n'
              '        __atomic_fetch_add(&g_al64, (long long)al64, __ATOMIC_RELAXED);\n'
              '        if (al64 <= 256) { __atomic_fetch_add(&g_a256, 1, __ATOMIC_RELAXED); }\n'
              '        if (al64 <= 512) { __atomic_fetch_add(&g_a512, 1, __ATOMIC_RELAXED); }\n'
              '        if (al64 <= 1024) { __atomic_fetch_add(&g_a1k, 1, __ATOMIC_RELAXED); }\n'
              '        if (al64 <= 2048) { __atomic_fetch_add(&g_a2k, 1, __ATOMIC_RELAXED); }\n'
              '        if (al64 > 2048) { __atomic_fetch_add(&g_aov, 1, __ATOMIC_RELAXED); }\n'
              '        if (g_alo == 0 || (long long)al64 < g_alo) { __atomic_store_n(&g_alo, (long long)al64, __ATOMIC_RELAXED); }\n'
              '        if ((long long)al64 > g_ahi) { __atomic_store_n(&g_ahi, (long long)al64, __ATOMIC_RELAXED); }')

A_GRID = 'const int32_t gx = gn[0], gy = gn[1], gz = gn[2];'
A_GRID_NEW = (A_GRID + '\n    g_gx = gx; g_gy = gy; g_gz = gz;')

A_NB = ('                    if (nb < 1) { nb = 1; }\n'
        '#ifdef RADIUS_PROBE')
A_NB_NEW = ('                    if (nb < 1) { nb = 1; }\n'
            '                    __atomic_fetch_add(&g_batch, 1, __ATOMIC_RELAXED);\n'
            '                    __atomic_fetch_add(&g_nbsum, (long long)nb, __ATOMIC_RELAXED);\n'
            '                    if (nb == 1) { __atomic_fetch_add(&g_nb1, 1, __ATOMIC_RELAXED); }\n'
            '#ifdef RADIUS_PROBE')

SYNCS = [('#1\n', 's1'), ('// #1b', 's1b'), ('// #2\n', 's2'), ('// #2b', 's2b'),
         ('syncAll();                                   // #3', 's3'),
         ('syncAll();                                   // #4', 's4'),
         ('syncAll();                                   // #5', 's5'),
         ('// #6', 's6')]


def build_exe(pkg):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in RS.INJ:
        assert core.count(old) == 1
        core = core.replace(old, new)
    assert core.count(A_CELL) == 1, 'cell anchor'
    core = core.replace(A_CELL, A_CELL_NEW)
    assert core.count(A_GRID) == 1, 'grid anchor'
    core = core.replace(A_GRID, A_GRID_NEW)
    A_SP = '        spNmax = RadiusSortCalib<DD>(u, spPbase, u.sramp, u.off8, spLeg96);'
    assert core.count(A_SP) == 1, 'calib anchor'
    core = core.replace(A_SP, A_SP + ' g_spn = spNmax;')
    assert core.count(A_NB) == 1, 'nb anchor'
    core = core.replace(A_NB, A_NB_NEW)
    # 逐个 syncAll 计数（按出现顺序 1..8）
    cnt = core.count('syncAll();')
    assert cnt == 8, 'expect 8 syncAll, got %d' % cnt
    parts_core = core.split('syncAll();')
    rebuilt = parts_core[0]
    for i, tail in enumerate(parts_core[1:], start=1):
        tag = {1: 's1', 2: 's1b', 3: 's2', 4: 's2b', 5: 's3', 6: 's4', 7: 's5', 8: 's6'}[i]
        rebuilt += '__atomic_fetch_add(&g_%s, 1, __ATOMIC_RELAXED); syncAll();' % tag + tail
    core = rebuilt
    parts = [
        '// auto (build/v2327_c5geo.py)  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', RS.SHIMBASE, RS.SHIMTXT,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, RS.RUNTIME, drv + DUMP,
    ]
    tag = '_geo_' + pkg
    tu = os.path.join(RS.OUTD, '_tu%s.cpp' % tag)
    exe = os.path.join(RS.OUTD, '_%s.exe' % tag)
    os.makedirs(RS.OUTD, exist_ok=True)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败')
    return exe, core


CASES = [
    ('c4 n20480 m16384 k64 D2 f32', 20480, 16384, 2, 64, 'f32'),
    ('c6 n8192  m12288 k17 D2 f32',  8192, 12288, 2, 17, 'f32'),
    ('c6 n8192  m24576 k31 D2 f32',  8192, 24576, 2, 31, 'f32'),
    ('c3 n16384 m8192  k64 D2 f16', 16384,  8192, 2, 64, 'f16'),
    ('c5 n57344 m5120  k64 D3 f16', 57344,  5120, 3, 64, 'f16'),
]


def main():
    exe, core = build_exe(PKG)
    pcap = {2: 4096, 3: 2048}
    print('=' * 150)
    print('[v2327_c5geo] %s  bn=%d' % (PKG, BN))
    hdr = ('%-29s %-11s %-5s %-6s %-7s %-6s %-5s %-4s %-5s %-5s %-4s %-5s' %
           ('case', 'Gs', '格', 'q/格', 'used', 'real', 'al64', 'min', 'max', 'T', '批/核', 'sync'))
    print(hdr)
    for (name, n, m, d, k, dt) in CASES:
        c = ab.case_of(name, n, m, d, k, 6.0, dtype=dt,
                       seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7, half=400)[1]
        out = os.path.join(RS.OUTD, 'geo_%s.txt' % name.replace(' ', '_'))
        raw, err = ab.run(exe, c, out, BN)
        if raw is None:
            print('%-29s CRASH %s' % (name, (err or '')[-160:]))
            continue
        ok, msg, det = RS.cmp_gold(raw, c)
        st = RS.parse_all(err)
        for ln in (err or '').split('\n'):
            if ln.startswith('GB '):
                for it in ln[3:].split():
                    kv = it.split('=', 1)
                    if len(kv) == 2:
                        try:
                            st[kv[0]] = int(kv[1])
                        except ValueError:
                            pass
        cells = st.get('cells', 0) or 1
        as_ = st.get('al64', 0) / cells
        if d == 2 and dt == 'f16':
            as_ = ((as_ + 255) // 256) * 256
        rowBo = (pcap[d] // 2) // ((k + 7) & ~7) if k % 8 else (pcap[d] // 2) // k
        T = int(min(16, int(pcap[d] / max(as_, 1)), rowBo))
        nsync = sum(st.get(x, 0) for x in ('s1', 's1b', 's2', 's2b', 's3', 's4', 's5', 's6'))
        print('%-29s %-11s %-5d %-6.1f %-7.0f %-6.0f %-5.0f %-4d %-5d %-4d %-5.1f %-4d %s' % (
            name, '(%d,%d,%d)' % (st.get('gx', 0), st.get('gy', 0), st.get('gz', 0)),
            st.get('cells', 0), st.get('qn', 0) / cells,
            st.get('used', 0) / cells, st.get('real', 0) / cells, as_,
            st.get('alo', 0), st.get('ahi', 0), T,
            st.get('batch', 0) / 40.0, nsync, 'OK' if ok else 'DIFF'))
        print('      └ 桶 al64: <=256 %d / <=512 %d / <=1k %d / <=2k %d / >2k %d | nb==1 批 %d/%d'
              ' | syncAll 明细 %s | 40 核 Σqn=%d (m=%d)' % (
                  st.get('a256', 0), st.get('a512', 0), st.get('a1k', 0), st.get('a2k', 0), st.get('aov', 0),
                  st.get('nb1', 0), st.get('batch', 0),
                  '/'.join(str(st.get(x, 0)) for x in ('s1', 's1b', 's2', 's2b', 's3', 's4', 's5', 's6')),
                  st.get('qn', 0), m))
        print('      └ spNmax=%s spOK 格=%s qsArm 格=%s poolg=%s calib=%s csr ok/no=%s/%s' % (
            st.get('spn', '?'), st.get('spok', '?'), st.get('qsarm', '?'), st.get('poolg', '?'),
            st.get('calib', '?'), st.get('csrok', '?'), st.get('csrno', '?')))
    print('=' * 150)


if __name__ == '__main__':
    main()
