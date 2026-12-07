# -*- coding: utf-8 -*-
"""v2306 c3 核查：判题 c3 形状（n=16385, k=64, D=2, fp16, !seg, ignSame=0, r=6.0）在
`v2285-c3-c6-combo` 里到底走哪条路、批宽被压到几、以及 spOK/qsArm 两个向量闸门各放进去多少查询。

两个探针：
  @@Q 锚在 `const bool qsArm = qsWant && spCal && (spLeg96 != 0);`（父包 L4996）⇒ 逐格
       bid c qn al64 used real spn spok qarm qwant
  @@B 锚在 `const int32_t w = nb * as;`（父包 L5170）⇒ 逐批
       bid c nb q qm as w spok  （`as` 与批宽 `nb` 的真值只能在这里读）

用法：python -B build\\v2306_c3ab.py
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
OUT = os.path.join(ROOT, 'build', 'v2306_ab_out')
os.makedirs(OUT, exist_ok=True)

PACKS = [('4', 'v2304-c6-batchcast'), ('6', 'v2306-c3-fast')]

ANCH = '            const bool qsArm = qsWant && spCal && (spLeg96 != 0);'
PRINT = (ANCH + '\n'
         '            fprintf(stderr, "@@Q bid=%d c=%d qn=%d al64=%d used=%d real=%d spn=%d '
         'spok=%d qarm=%d qwant=%d\\n", (int)a.bid, (int)c, (int)qn, (int)al64, (int)used, '
         '(int)real, (int)spNmax, (int)spOK, (int)qsArm, (int)qsWant); fflush(stderr);')

ANCHB = '                    const int32_t w = nb * as;'
PRINTB = (ANCHB + '\n'
          '                    fprintf(stderr, "@@B bid=%d c=%d nb=%d q=%d qm=%d as=%d w=%d '
          'spok=%d\\n", (int)a.bid, (int)c, (int)nb, (int)q, (int)qm, (int)as, (int)w, '
          '(int)spOK); fflush(stderr);')

ANCHH = 'const int32_t nhx = (int32_t)nhv[tq];'
PRINTH = (ANCHH + '\n'
          '                            fprintf(stderr, "@@H ps=%d hn=%d al64=%d\\n", (int)postS, '
          '(int)nhx, (int)al64); fflush(stderr);')

RE_H = re.compile(r'@@H ps=(-?\d+) hn=(-?\d+) al64=(-?\d+)')

RE_Q = re.compile(r'@@Q bid=(-?\d+) c=(-?\d+) qn=(-?\d+) al64=(-?\d+) used=(-?\d+) real=(-?\d+) '
                  r'spn=(-?\d+) spok=(-?\d+) qarm=(-?\d+) qwant=(-?\d+)')
RE_B = re.compile(r'@@B bid=(-?\d+) c=(-?\d+) nb=(-?\d+) q=(-?\d+) qm=(-?\d+) as=(-?\d+) w=(-?\d+) '
                  r'spok=(-?\d+)')

# 判题 c3 口径：n=16385, D=2, k=64, fp16, r=6.0, 单批, ignSame=0（见 run_suite 的 csr-c3-d2k64-f16）
CASES = [
    ('c3-n16385-k64-m512', 16385, 512, 64, 6.0),
    ('c3-n16385-k64-m768', 16385, 768, 64, 6.0),
    ('c3-n16385-k64-m1023', 16385, 1023, 64, 6.0),
]


def build_exe(pkg, tag):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX %s' % old[:40]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for a0, p0, tag0 in ((ANCH, PRINT, 'Q'), (ANCHB, PRINTB, 'B'), (ANCHH, PRINTH, 'H')):
        assert core.count(a0) == 1, 'anchor %s count %d in %s' % (tag0, core.count(a0), pkg)
        core = core.replace(a0, p0)
    for old, new in rs.INJ:
        assert core.count(old) == 1, '%s INJ %s' % (pkg, old[:50])
        core = core.replace(old, new)
    parts = ['// autogen build/v2306_c3ab.py pkg=%s' % pkg,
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


def pct(v, tot):
    return (100.0 * v / tot) if tot else 0.0


def main():
    exes = dict((tag, build_exe(pkg, tag)) for tag, pkg in PACKS)
    print('%-22s %-2s %5s %7s %7s %7s %7s %7s %7s' % (
        'case', 'pk', 'cells', 'qn_sum', 'spOK_q', 'qsA_q', 'scal_q', 'al64max', 'qn_max'))
    print('-' * 92)
    for name, n, m, k, r in CASES:
        case = ab.case_of(name, n, m, 2, k, r, ign=False, dtype='f16',
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 11,
                          nohit=False, same=False, bx=1, by=1, half=400)[1]
        out = os.path.join(OUT, 'x_%s.txt' % name)
        for tag, _ in PACKS:
            raw, err = ab.run(exes[tag], case, out, 40, 0, 0, 0)
            ok = rs.cmp_gold(raw, case)[0] if raw is not None else None
            rows = [tuple(int(x) for x in mt.groups()) for mt in RE_Q.finditer(err or '')]
            brows = [tuple(int(x) for x in mt.groups()) for mt in RE_B.finditer(err or '')]
            cells = len(rows)
            qn_sum = sum(r0[2] for r0 in rows)
            spok_q = sum(r0[2] for r0 in rows if r0[7] == 1)
            qsa_q = sum(r0[2] for r0 in rows if r0[8] == 1)
            scal_q = sum(r0[2] for r0 in rows if r0[7] == 0 and r0[8] == 0)
            al64max = max([r0[3] for r0 in rows] or [0])
            qnmax = max([r0[2] for r0 in rows] or [0])
            print('%-22s %-2s %5d %7d %7d %7d %7d %7d %7d  gold=%s' % (
                name, tag, cells, qn_sum, spok_q, qsa_q, scal_q, al64max, qnmax,
                'OK' if ok else ('BAD' if ok is False else '?')))
            print('    spOK %5.1f%%  qsArm %5.1f%%  必走标量插入排序 %5.1f%%' % (
                pct(spok_q, qn_sum), pct(qsa_q, qn_sum), pct(scal_q, qn_sum)))
            if rows:
                al = sorted(r0[3] for r0 in rows if r0[5] > 0)
                if al:
                    print('    al64: min=%d p50=%d p90=%d max=%d   spNmax=%d' % (
                        al[0], al[len(al) // 2], al[(len(al) * 9) // 10], al[-1], rows[0][6]))
            hrows = [tuple(int(x) for x in mt.groups()) for mt in RE_H.finditer(err or '')]
            if hrows:
                hn = sorted(h[1] for h in hrows)
                ps = sum(1 for h in hrows if h[0] == 1)
                ops = sum(int(x * (x ** 0.25)) if x > 1 else 0 for x in hn)
                print('    postS 查询=%d/%d   hn: min=%d p50=%d p90=%d max=%d   Hill 比较数≈%d (≈%d cycle, 22/次)' % (
                    ps, len(hrows), hn[0], hn[len(hn) // 2], hn[(len(hn) * 9) // 10], hn[-1],
                    ops, ops * 22))
            if brows:
                nbs = sorted(b[2] for b in brows)
                ases = sorted(set(b[5] for b in brows))
                print('    批数=%d  nb: min=%d p50=%d max=%d   as 取值=%s  w_max=%d  spOK批=%d/%d' % (
                    len(brows), nbs[0], nbs[len(nbs) // 2], nbs[-1], ases,
                    max(b[6] for b in brows),
                    sum(1 for b in brows if b[7] == 1), len(brows)))
    print('-' * 92)
    print('scal_q = 既不进 spOK 也不进 qsArm 的查询数 = 必走 O(nhx*kk) 标量插入排序')
    return 0


if __name__ == '__main__':
    sys.exit(main())
