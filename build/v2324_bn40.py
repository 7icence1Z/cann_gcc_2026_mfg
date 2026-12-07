# -*- coding: utf-8 -*-
"""v2324 bn=40 压测：判题拓扑 40 核伪并发 + 批宽/批循环插桩（不改包本体）。

覆盖（`AGENTS.md` §0.3 判题形状）：
  c4  D=2 f32 n=20480 m=16384 k=64  ign=0/1
  c6  D=2 f32 n=8192  m=12288/24576 k=17/31 ign=0/1
  c3  D=2 f16 n=16384 m=8192  k=64
  c5  D=3 f16 n=57344 m=5120  k=64
校验：golden 逐字节 `diff==0`、`Σnq==m`、每核 `ok`（csr_ok/csr_no）、
      `spOK` 臂计数、`GatherMask`/`Cast` 批循环执行次数与平均 `nb`。

用法：python -B build/v2324_bn40.py [包名]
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

PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2324-csr-qbatch'
BN = 40

# ---- 额外插桩（批宽 / 两个批循环 / 查询覆盖）----
DECL2 = RS.DECL + (
    'static long long g_qb_batch = 0;   // 距离批进入次数\n'
    'static long long g_qb_nbsum = 0;   // Σ nb（算平均批宽）\n'
    'static long long g_qb_nb8   = 0;   // nb >= 8 的批数\n'
    'static long long g_qb_gm    = 0;   // GatherMask 批循环迭代次数\n'
    'static long long g_qb_cast  = 0;   // Cast 批循环迭代次数\n'
    'static long long g_qb_qsum  = 0;   // Σ qn（每核一次）\n'
)
DUMP2 = RS.DUMP + (
    '\nnamespace { struct V2324Dump { ~V2324Dump() {\n'
    '    fprintf(stderr, "QB batch=%lld nbsum=%lld nb8=%lld gm=%lld cast=%lld qsum=%lld\\n",\n'
    '        g_qb_batch, g_qb_nbsum, g_qb_nb8, g_qb_gm, g_qb_cast, g_qb_qsum);\n'
    '} } g_v2324_dump; }\n'
)
QSUM_ANCHOR = 'for (int32_t qp = 0; qp < qn; qp += RadiusCsrUB<DD>::qblk) {'
QSUM_NEW = ('{ __atomic_fetch_add(&g_qb_qsum, (long long)qn, __ATOMIC_RELAXED); } '
            + QSUM_ANCHOR)
INJ2 = RS.INJ + [
    ('const int32_t w = nb * as;',
     '__atomic_fetch_add(&g_qb_batch, 1, __ATOMIC_RELAXED);\n'
     '                    __atomic_fetch_add(&g_qb_nbsum, (long long)nb, __ATOMIC_RELAXED);\n'
     '                    if (nb >= 8) { __atomic_fetch_add(&g_qb_nb8, 1, __ATOMIC_RELAXED); }\n'
     '                    const int32_t w = nb * as;'),
    ('GatherMask(ddI[(uint32_t)(tq * as)]',
     '__atomic_fetch_add(&g_qb_gm, 1, __ATOMIC_RELAXED); GatherMask(ddI[(uint32_t)(tq * as)]'),
    ('Cast(rw, u.dd[(uint32_t)(tq * as)], RoundMode::CAST_NONE, (uint32_t)nc8);',
     '__atomic_fetch_add(&g_qb_cast, 1, __ATOMIC_RELAXED);\n'
     '                                Cast(rw, u.dd[(uint32_t)(tq * as)], RoundMode::CAST_NONE, (uint32_t)nc8);'),
]


def build_exe(pkg):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in INJ2:
        n = core.count(old)
        assert n == 1, '插桩锚点命中 %d 次: %s' % (n, old[:70])
        core = core.replace(old, new)
    nq = core.count(QSUM_ANCHOR)
    assert nq >= 1, 'qn 锚点缺失'
    core = core.replace(QSUM_ANCHOR, QSUM_NEW)
    parts = [
        '// auto (build/v2324_bn40.py)  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECL2, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', RS.SHIMBASE, RS.SHIMTXT,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, RS.RUNTIME, drv + DUMP2,
    ]
    tag = '_bn40_' + pkg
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
    return exe, time.monotonic() - t0, nq


# name, n, m, d, k, r, dtype, ign, same
CASES = [
    ('c4-n20480-m16384-k64-f32',        20480, 16384, 2, 64, 6.0, 'f32', 0, False),
    ('c4-n20480-m20480-k64-f32-ign',    20480, 20480, 2, 64, 6.0, 'f32', 1, True),
    ('c6-n8192-m12288-k17-f32',          8192, 12288, 2, 17, 6.0, 'f32', 0, False),
    ('c6-n8192-m24576-k31-f32',          8192, 24576, 2, 31, 6.0, 'f32', 0, False),
    ('c6-n8192-m8192-k17-f32-ign',       8192,  8192, 2, 17, 6.0, 'f32', 1, True),
    ('c6-n8192-m8192-k31-f32-ign',       8192,  8192, 2, 31, 6.0, 'f32', 1, True),
    ('c3-n16384-m8192-k64-f16',         16384,  8192, 2, 64, 6.0, 'f16', 0, False),
    ('c5-n57344-m5120-k64-f16-d3',      57344,  5120, 3, 64, 6.0, 'f16', 0, False),
]


def main():
    exe, cdt, nq_anchor = build_exe(PKG)
    print('=' * 118)
    print('[v2324_bn40] %s   bn=%d   编译 %.1f s   (qn 锚点 %d 处)' % (PKG, BN, cdt, nq_anchor))
    print('=' * 118)
    hdr = ('%-30s %-4s %-6s %-5s %-5s %-5s %-5s %-5s %-5s %-6s' %
           ('case', 'br', 'diff', 'qsum/m', 'ok/40', 'batch', 'avgT', 'nb>=8', 'gm', 'cast'))
    print(hdr)
    bad = []
    for (name, n, m, d, k, r, dt, ign, same) in CASES:
        c = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                       seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                       same=same, bx=1, by=1, half=400)[1]
        out = os.path.join(RS.OUTD, 'bn40_%s.txt' % name)
        t0 = time.monotonic()
        raw, err = ab.run(exe, c, out, BN)
        rd = time.monotonic() - t0
        if raw is None:
            print('%-30s b%-3d CRASH %s' % (name, BN, (err or '')[-160:]))
            bad.append((name, 'CRASH'))
            continue
        ok, msg, det = RS.cmp_gold(raw, c)
        st = RS.parse_all(err)
        for ln in (err or '').split('\n'):
            if ln.startswith('QB '):
                for it in ln[3:].split():
                    kv = it.split('=', 1)
                    if len(kv) == 2:
                        try:
                            st[kv[0]] = int(kv[1])
                        except ValueError:
                            pass
        qsum = st.get('qsum', 0)
        batch = st.get('batch', 0)
        nbsum = st.get('nbsum', 0)
        avgT = (nbsum / batch) if batch else 0.0
        print('%-30s b%-3d %-6s %-5s %-5s %-5d %-5.1f %-5d %-5d %-6d %5.0f ms' % (
            name, BN, 'PASS' if ok else 'FAIL',
            '%s/%d' % (qsum, m), '%d/40' % st.get('csrok', 0),
            batch, avgT, st.get('nb8', 0), st.get('gm', 0), st.get('cast', 0), rd * 1e3))
        if not ok:
            print('     └ %s %s' % (msg, det))
            bad.append((name, 'DIFF'))
        if qsum != m:
            print('     └ Σnq=%d != m=%d (查询覆盖不完整)' % (qsum, m))
            bad.append((name, 'QSUM'))
        if st.get('csrok', 0) != BN:
            print('     └ csr_ok=%d/40（有核回落标量链）' % st.get('csrok', 0))
    print('-' * 118)
    print('结论: %s' % ('全部 PASS' if not bad else 'FAIL %s' % bad))
    print('RESULT: %s' % ('PASS' if not bad else 'FAIL'))


if __name__ == '__main__':
    main()
