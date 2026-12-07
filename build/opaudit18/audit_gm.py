# -*- coding: utf-8 -*-
"""opaudit18/audit_gm —— 数清 c4 到底执行了多少次 **GM 标量存**（只改内存里的 TU，包体不动）。

背景：`lanegap` 报 13.5 次标量存/查询（= 986 cycle/查询 @73），`qoverlap` 报 ~3 次/查询。
本脚本把 `radius.cpp` 里所有 `p{SX,SY,SZ,SJ,QX,QY,QZ,QJ,CN,XY}[i] = v;` 逐行换成
`GMS(addr, v, 行号)`（语义逐位不变），40 线程走原子加，输出每行的**执行次数**。

判据：① 总数 × / m 是否 = 13.5；② 这些行在 c4（`RadiusGlobalCSR`）上是否真被执行。
"""
import io
import os
import re
import subprocess
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402

ab = RS.ab
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2571-yub'
BN = 40
M = 7585.0
N = 24025.0

MYDEF = '''
#include <cstdio>
static long long g_gm[7000];
#define GMS(A, V, ID) do { __atomic_fetch_add(&g_gm[ID], 1, __ATOMIC_RELAXED); (A) = (V); } while (0)
'''

DUMPMY = '''
namespace { struct GmDump { ~GmDump() {
    for (int i = 0; i < 7000; ++i) {
        if (g_gm[i] == 0) { continue; }
        fprintf(stderr, "GMST %d %lld\\n", i, g_gm[i]);
    }
    fprintf(stderr, "GMEND\\n");
} } g_gm_dump; }
'''

PAT = re.compile(r'\bp(SX|SY|SZ|SJ|QX|QY|QZ|QJ|CN|XY)\[([^\]\n]*)\]\s*=\s*([^;]*);', re.S)


def build_exe(pkg):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)

    srcp = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    core = ab.SIM.extract_core(srcp)
    with io.open(srcp, encoding='utf-8') as f:
        src = f.read()
    mline = src.split('\n').index('// ======== [CORE-BEGIN] ========') + 1

    hits = []

    def _rep(mo):
        # core 首行是空串（marker 行剩余），core.split('\n') 与 radius.cpp 行号差 = mline
        off = core[:mo.start()].count('\n')
        ln = mline + off
        hits.append((ln, mo.group(1)))
        return 'GMS(p%s[%s], %s, %d);' % (mo.group(1), mo.group(2), mo.group(3).strip(), ln)

    core2, nsub = PAT.subn(_rep, core)
    assert nsub == len(hits), (nsub, len(hits))
    print('[patch] %d 处 GM 标量存（%d 个不同行）' % (nsub, len(set(h[0] for h in hits))))
    for ln, ptr in sorted(set(hits)):
        print('    L%-5d p%s' % (ln, ptr))

    lin = '#line %d "radius.cpp"' % mline
    parts = [
        '// auto (build/opaudit18/audit_gm.py)  pkg=%s' % pkg,
        MYDEF, RS.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', RS.SHIMBASE, RS.SHIMTXT,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        lin, core2, RS.RUNTIME, drv + DUMPMY,
    ]
    tu = os.path.join(RS.OUTD, '_tu_gm_%s.cpp' % pkg)
    exe = os.path.join(RS.OUTD, '_gm_%s.exe' % pkg)
    os.makedirs(RS.OUTD, exist_ok=True)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    r = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', tu, '-o', exe],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode != 0:
        print(r.stderr[-5000:])
        raise SystemExit('compile failed')
    print('[build] %s  (%d B)' % (exe, os.path.getsize(exe)))
    return exe, src, mline, set(h[0] for h in hits)


CASE = ('c4-n24025-m7585-k64-f32', 24025, 7585, 2, 64, 6.0, 'f32')


def main():
    exe, src, mline, lines = build_exe(PKG)
    nm, n, m, d, k, r, dt = CASE
    c = ab.case_of(nm, n, m, d, k, r, ign=False, dtype=dt,
                   seed=(zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7,
                   same=False, bx=1, by=1, half=400)[1]
    out = os.path.join(RS.OUTD, 'gm_%s.txt' % nm)
    raw2, err = ab.run(exe, c, out, BN)
    if raw2 is None:
        raise SystemExit('CRASH %s' % (err or '')[-400:])
    ok, msg, det = RS.cmp_gold(raw2, c)
    got = {}
    for ln in (err or '').split('\n'):
        if ln.startswith('GMST '):
            a = ln[5:].split()
            got[int(a[0])] = int(a[1])
    srl = src.split('\n')
    print('=' * 96)
    print('%s  %s   bn=%d' % (nm, 'PASS' if ok else 'FAIL ' + msg, BN))
    tot = 0
    for ln in sorted(got, key=lambda x: -got[x]):
        tot += got[ln]
        perq = got[ln] / M
        print('    %8d L%-5d  %6.3f/查询  %s' % (got[ln], ln, perq, srl[ln - 1].strip()[:88]))
    print('    %8s %d  = %.3f/查询   (= %.3f/点，n=%.0f)'
          % ('Σ GM 存', tot, tot / M, tot / N, N))
    print('    %8s %s' % ('零执行行', sorted(lines - set(got)) or '无'))
    assert ok, 'golden 不一致：仪器不可信'


if __name__ == '__main__':
    main()
