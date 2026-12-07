# -*- coding: utf-8 -*-
"""probe_ring — v2589-tripipe 环槽预取的机制插桩（只读包本体，产物全在 build/tripipe/）。

回答 AGENTS §20 的两个问题：
  ① bn=40 判题拓扑下，环槽分支**到底跑没跑**（不是"门禁全绿"）；
  ② 每核每个格：triOn 命中 / 环预取未命中改直填 / 环预取发射成功 / 发射失败（pal 超槽）/ 父包路径发射，
     以及 `al64`、`pal` 的最大值（决定了槽宽 RING_S 够不够）。

用法： python -X utf8 -B build/tripipe/probe_ring.py
"""
import io
import os
import subprocess
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402

ab = RS.ab
PKG = 'v2589-tripipe'
BN = 40
CASE = ('c4-n24025-m7585-k64-f32', 24025, 7585, 2, 64, 6.0, 'f32', 0, False)

DECL = RS.DECL + (
    'static long long g_r_cell = 0;      // 进到 al64 判定后的格数（含所有分支）\n'
    'static long long g_r_tri = 0;       // triOn 为真的格数\n'
    'static long long g_r_hit = 0;       // triOn 且 pfCell 命中（环预取到货、走搬移）\n'
    'static long long g_r_direct = 0;    // triOn 但未命中（直填）\n'
    'static long long g_r_fire = 0;      // 环预取发射成功（preal>0 && pal<=RING_S）\n'
    'static long long g_r_fail = 0;      // triOn 但预取发射失败（pal>RING_S 或 preal==0）\n'
    'static long long g_r_pfire = 0;     // 父包 halfP 路径发射成功（!triOn && dblOn 且成功）\n'
    'static long long g_r_maxpal = 0;\n'
    'static long long g_r_maxal = 0;\n'
    'static long long g_r_nq = 0;        // Σ 本核每格查询数（应 == m）\n'
)

DUMP = RS.DUMP + (
    '\nnamespace { struct RingDump { ~RingDump() {\n'
    '    fprintf(stderr, "RING cell=%lld tri=%lld hit=%lld direct=%lld fire=%lld fail=%lld '
    'pfire=%lld maxpal=%lld maxal=%lld nq=%lld\\n",\n'
    '        g_r_cell, g_r_tri, g_r_hit, g_r_direct, g_r_fire, g_r_fail, g_r_pfire,\n'
    '        g_r_maxpal, g_r_maxal, g_r_nq);\n'
    '} } g_ring_dump; }\n'
)

ANCHORS = [
    # 1) 每格计数 + triOn 的命中/直填拆分
    ('const bool    pfHit = triOn ? (pfCell[c & 3] == c) : (pfC == c);',
     '__atomic_fetch_add(&g_r_cell, 1, __ATOMIC_RELAXED);\n'
     '        const bool    pfHit = triOn ? (pfCell[c & 3] == c) : (pfC == c);\n'
     '        if (triOn) {\n'
     '            __atomic_fetch_add(&g_r_tri, 1, __ATOMIC_RELAXED);\n'
     '            if (pfHit) { __atomic_fetch_add(&g_r_hit, 1, __ATOMIC_RELAXED); }\n'
     '            else       { __atomic_fetch_add(&g_r_direct, 1, __ATOMIC_RELAXED); }\n'
     '        }'),
    # 2) 发射成功：区分环 / 父包
    ('if (triOn) { pfCell[nc & 3] = nc; pfBase[nc & 3] = (int32_t)slN; }',
     'if (triOn) { __atomic_fetch_add(&g_r_fire, 1, __ATOMIC_RELAXED);\n'
     '                    if (pal > g_r_maxpal) { g_r_maxpal = pal; }\n'
     '                    pfCell[nc & 3] = nc; pfBase[nc & 3] = (int32_t)slN; }'),
    # 3) 发射失败（pal 超槽 或 preal==0）
    ('if (preal > 0 && pal <= slCap) {',
     'if (!(preal > 0 && pal <= slCap) && triOn) { '
     '__atomic_fetch_add(&g_r_fail, 1, __ATOMIC_RELAXED); }\n'
     '                            if (preal > 0 && pal <= slCap) {'),
    # 4) 父包路径发射成功计数（pfC 分支）
    ('else { pfOff = (int32_t)slN; pfC = nc; }',
     'else { __atomic_fetch_add(&g_r_pfire, 1, __ATOMIC_RELAXED); pfOff = (int32_t)slN; pfC = nc; }'),
    # 5) al64 最大值
    ('const int32_t al64 = (used + 63) & ~63;',
     'const int32_t al64 = (used + 63) & ~63;\n'
     '        if (al64 > g_r_maxal) { g_r_maxal = al64; }'),
    # 6) Σnq（跳过 qn<=0 的格之后仍逐格累加真实 qn）
    ('const int32_t qn  = qHi - qLo;',
     'const int32_t qn  = qHi - qLo;\n'
     '        if (qn > 0) { __atomic_fetch_add(&g_r_nq, (long long)qn, __ATOMIC_RELAXED); }'),
]


def build_exe():
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp'))
    for old, new in RS.INJ:
        assert core.count(old) == 1, 'INJ: %s' % old[:60]
        core = core.replace(old, new)
    for old, new in ANCHORS:
        n = core.count(old)
        assert n == 1, 'RING anchor %d: %s' % (n, old[:70])
        core = core.replace(old, new)
    parts = [
        '// auto (build/tripipe/probe_ring.py)  pkg=%s' % PKG,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', RS.SHIMBASE, RS.SHIMTXT,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, RS.RUNTIME, drv + DUMP,
    ]
    os.makedirs(RS.OUTD, exist_ok=True)
    tu = os.path.join(RS.OUTD, '_tu_ring_%s.cpp' % PKG)
    exe = os.path.join(RS.OUTD, '_ring_%s.exe' % PKG)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    r = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', tu, '-o', exe],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode != 0:
        print((r.stdout or '') + (r.stderr or '')[-4000:])
        raise SystemExit('compile failed')
    print('[build] %s  (%d B)' % (exe, os.path.getsize(exe)))
    return exe


def main():
    exe = build_exe()
    nm, n, m, d, k, r, dt, ign, same = CASE
    c = ab.case_of(nm, n, m, d, k, r, ign=bool(ign), dtype=dt,
                   seed=(zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7,
                   same=same, bx=1, by=1, half=400)[1]
    out = os.path.join(RS.OUTD, 'ring_%s.txt' % nm)
    raw, err = ab.run(exe, c, out, BN)
    if raw is None:
        raise SystemExit('CRASH %s' % (err or '')[-400:])
    ok, msg, det = RS.cmp_gold(raw, c)
    pa = RS.parse_all(err)
    print('=' * 100)
    print('%s  %s  bn=%d  [LOCAL] csrok=%s csrno=%s poolg=%s spok=%s gmsk=%s'
          % (nm, 'PASS' if ok else 'FAIL', BN, pa.get('csrok'), pa.get('csrno'),
             pa.get('poolg'), pa.get('spok'), pa.get('gmsk')))
    for ln in (err or '').split('\n'):
        if ln.startswith('RING '):
            print(ln)
            for it in ln[5:].split():
                kv = it.split('=', 1)
                if len(kv) == 2:
                    print('  %-8s %s   /核 %.1f' % (kv[0], kv[1], int(kv[1]) / float(BN)))
    if not ok:
        print('DIFF %s %s' % (msg, det))
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
