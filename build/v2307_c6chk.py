# -*- coding: utf-8 -*-
"""v2307 c6 根因排查：判题 c6 形状上 `spOK` / `rowW` / `nb` / `as` 的真值（父 v2285 vs v2304）。

锚 `const int32_t w = nb * as;`（v2285 L5170 / v2304 L5192，逐批一次）。
用法：python -B build\\v2307_c6chk.py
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
OUT = os.path.join(ROOT, 'build', 'v2307_chk_out')
os.makedirs(OUT, exist_ok=True)

PACKS = [('7', 'v2307-c4c6-combo')]
PACKS = [(t, p) for t, p in PACKS if os.path.isdir(os.path.join(ROOT, 'ops', 'radius', p))]

ANCH = 'const int32_t w = nb * as;'
PRINT = (ANCH + '\n'
         ' fprintf(stderr, "@@W bid=%d c=%d qn=%d nb=%d as=%d w=%d spok=%d roww=%d al=%d '
         'real=%d\\n", (int)a.bid, (int)c, (int)qn, (int)nb, (int)as, (int)w, '
         '(int)spOK, (int)rowW, (int)al, (int)real); fflush(stderr);')

RE_W = re.compile(r'@@W bid=(-?\d+) c=(-?\d+) qn=(-?\d+) nb=(-?\d+) as=(-?\d+) w=(-?\d+) spok=(-?\d+) '
                  r'roww=(-?\d+) al=(-?\d+) real=(-?\d+)')

CASES = [
    ('k24n8192m8192', 8192, 8192, 24, 0.126),
    ('k20n8192m8192', 8192, 8192, 20, 0.126),
    ('k16n8192m8192', 8192, 8192, 16, 0.126),
]


def build_exe(pkg, tag):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX %s' % old[:40]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    assert core.count(ANCH) == 1, 'anchor count %d in %s' % (core.count(ANCH), pkg)
    pr = PRINT if 'bool rowW' in core else PRINT.replace('(int)rowW', '0')
    core = core.replace(ANCH, pr)
    for old, new in rs.INJ:
        assert core.count(old) == 1, '%s INJ %s' % (pkg, old[:50])
        core = core.replace(old, new)
    parts = ['// autogen build/v2307_c6chk.py pkg=%s' % pkg,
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
    for name, n, m, k, r in CASES:
        case = ab.case_of(name, n, m, 2, k, r, ign=False, dtype='f32',
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 11,
                          nohit=False, same=False, bx=1, by=1, half=400)[1]
        out = os.path.join(OUT, 'x_%s.txt' % name)
        for tag, pkg in PACKS:
            raw, err = ab.run(exes[tag], case, out, 40, 0, 0, 0)
            ok = rs.cmp_gold(raw, case)[0] if raw is not None else None
            rows = [tuple(int(x) for x in mt.groups()) for mt in RE_W.finditer(err or '')]
            if not rows:
                print('%-22s %-2s  样本 0 行（锚未命中）' % (name, tag))
                continue
            qn = sum(r0[2] for r0 in rows)
            spok = sum(1 for r0 in rows if r0[6] == 1)
            rowv = sum(1 for r0 in rows if r0[7] == 1)
            nb = sorted(r0[3] for r0 in rows)
            ases = sorted(set(r0[4] for r0 in rows))
            print('%-22s %-2s %-22s gold=%s  批=%d qn=%d  spOK批=%d  rowW批=%d  nb: min=%d p50=%d max=%d  '
                  'as=%s  al: p50=%d max=%d  real: p50=%d min=%d' % (
                      name, tag, pkg[:22], 'OK' if ok else ('BAD' if ok is False else '?'),
                      len(rows), qn, spok, rowv, nb[0], nb[len(nb) // 2], nb[-1], ases,
                      sorted(r0[8] for r0 in rows)[len(rows) // 2], max(r0[8] for r0 in rows),
                      sorted(r0[9] for r0 in rows)[len(rows) // 2], min(r0[9] for r0 in rows)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
