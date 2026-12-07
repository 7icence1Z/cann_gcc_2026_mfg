# -*- coding: utf-8 -*-
"""v2303 核查：c6 矩阵里每个格的 qn / al64 / spOK / qsArm —— 判 (qn < 8) 与 spNmax=256 到底挡掉多少。

锚点：`RadiusGlobalCSR` 内 `const bool qsArm = qsWant && spCal && (spLeg96 != 0);`（父包 L4996）。
输出 `@@Q bid c qn al64 used real spn spok qarm qwant`，逐格一行。

用法：python -B build\\v2304_qn.py
"""
import importlib.util
import io
import os
import re
import subprocess
import sys
import zlib

ROOT = r'D:\cann_gcc_2026_mfg'
os.chdir(ROOT)
spec = importlib.util.spec_from_file_location('rs', os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py'))
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)
ab = rs.ab
OUT = os.path.join(ROOT, 'build', 'v2304_out')
os.makedirs(OUT, exist_ok=True)

PACKS = [('P', 'v2285-c3-c6-combo'), ('5', 'v2295-c6-qsmall'), ('4', 'v2304-c6-batchcast')]
ANCH = '            const bool qsArm = qsWant && spCal && (spLeg96 != 0);'
PRINT = (ANCH + '\n'
         '            fprintf(stderr, "@@Q bid=%d c=%d qn=%d al64=%d used=%d real=%d spn=%d '
         'spok=%d qarm=%d qwant=%d\\n", (int)a.bid, (int)c, (int)qn, (int)al64, (int)used, '
         '(int)real, (int)spNmax, (int)spOK, (int)qsArm, (int)qsWant); fflush(stderr);')

RE_Q = re.compile(r'@@Q bid=(-?\d+) c=(-?\d+) qn=(-?\d+) al64=(-?\d+) used=(-?\d+) real=(-?\d+) '
                  r'spn=(-?\d+) spok=(-?\d+) qarm=(-?\d+) qwant=(-?\d+)')

CASES = [
    ('q-k12-n4096-m12288', 4096, 12288, 12, 0.126),
    ('q-k12-n8192-m12288', 8192, 12288, 12, 0.126),
    ('q-k17-n8192-m12288', 8192, 12288, 17, 0.126),
    ('q-k17-n6000-m12288', 6000, 12288, 17, 0.126),
    ('q-k20-n8192-m16128', 8192, 16128, 20, 0.126),
    ('q-k30-n8192-m16128', 8192, 16128, 30, 0.126),
]


def build_exe(pkg, tag):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX %s' % old[:40]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    assert core.count(ANCH) == 1, 'anchor %d in %s' % (core.count(ANCH), pkg)
    core = core.replace(ANCH, PRINT)
    for old, new in rs.INJ:
        assert core.count(old) == 1, '%s INJ %s' % (pkg, old[:50])
        core = core.replace(old, new)
    parts = ['// autogen build/v2304_qn.py pkg=%s' % pkg,
             '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
             rs.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             '#define V2202_SHIM_INLINED 1', rs.SHIMBASE, rs.SHIMTXT,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core,
             rs.RUNTIME, drv + rs.DUMP]
    tu = os.path.join(OUT, '_tu_%s.cpp' % pkg)
    exe = os.path.join(OUT, '_%s.exe' % pkg)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        errs = [l for l in ((p.stdout or '') + (p.stderr or '')).split('\n') if 'error:' in l]
        sys.stderr.write('\n'.join(errs[:10]) + '\n')
        raise SystemExit('编译失败 ' + pkg)
    return exe


def main():
    exes = dict((tag, build_exe(pkg, tag)) for tag, pkg in PACKS)
    print('%-22s %-2s %6s %7s %7s %7s %7s %7s %7s' % (
        'case', 'pk', 'cells', 'qn_sum', 'qn<8', 'qn>=8', 'spOK_q', 'qsA_q', 'scal_q'))
    print('-' * 96)
    for name, n, m, k, r in CASES:
        case = ab.case_of(name, n, m, 2, k, r, ign=False, dtype='f32',
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 11,
                          nohit=False, same=False, bx=1, by=1, half=400)[1]
        out = os.path.join(OUT, 'x_%s.txt' % name)
        for tag, _ in PACKS:
            raw, err = ab.run(exes[tag], case, out, 40, 0, 0, 0)
            ok = rs.cmp_gold(raw, case)[0] if raw is not None else None
            rows = [tuple(int(x) for x in mt.groups()) for mt in RE_Q.finditer(err or '')]
            cells = len(rows)
            qn_sum = sum(r0[2] for r0 in rows)
            q_lo = sum(r0[2] for r0 in rows if r0[2] < 8)
            q_hi = sum(r0[2] for r0 in rows if r0[2] >= 8)
            spok_q = sum(r0[2] for r0 in rows if r0[7] == 1)
            qsa_q = sum(r0[2] for r0 in rows if r0[8] == 1)
            scal_q = sum(r0[2] for r0 in rows if r0[7] == 0 and r0[8] == 1 and False)
            scal_q = sum(r0[2] for r0 in rows if r0[7] == 0 and r0[8] == 0)
            print('%-22s %-2s %6d %7d %7d %7d %7d %7d %7d  gold=%s' % (
                name, tag, cells, qn_sum, q_lo, q_hi, spok_q, qsa_q, scal_q,
                'OK' if ok else ('BAD' if ok is False else '?')))
            if tag == 'P':
                al = [r0[3] for r0 in rows if r0[5] > 0]
                if al:
                    al.sort()
                    print('%-22s %-2s   al64: min=%d p50=%d p90=%d max=%d  spn=%d  qn: min=%d p50=%d max=%d' % (
                        '', '', al[0], al[len(al) // 2], al[(len(al) * 9) // 10], al[-1],
                        rows[0][6], min(r0[2] for r0 in rows), sorted(r0[2] for r0 in rows)[len(rows) // 2],
                        max(r0[2] for r0 in rows)))
    print('-' * 96)
    print('qn_sum = 本核在各格上的查询总数（应 ≈ m/40）；scal_q = 既非 spOK 也非 qsArm 的格上的查询数 = 必走标量插入排序的查询数')
    return 0


if __name__ == '__main__':
    sys.exit(main())
