# -*- coding: utf-8 -*-
"""v2312 c6 仪器化：判题 c6 形状上 `al / hn / qn / nb / as / spOK / rowW / postS / rst` 的真值。

目的（唯一）：确定 c6 的 233 cycle/查询 里那四项（2x Adds over al / 3x over w / GatherMask / 写 gST）
哪一项真正可删。锚 `const int32_t w = nb * as;`（逐批一次，v2307 L5078）。

用法：python -B build\\v2312_c6qn.py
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
OUT = os.path.join(ROOT, 'build', 'v2312_qn_out')
os.makedirs(OUT, exist_ok=True)

PACKS = [('7', 'v2307-c4c6-combo')]
PACKS = [(t, p) for t, p in PACKS if os.path.isdir(os.path.join(ROOT, 'ops', 'radius', p))]

ANCH = 'const int32_t w = nb * as;'
PRINT = (ANCH + '\n'
         ' fprintf(stderr, "@@W bid=%d c=%d qn=%d nb=%d as=%d w=%d spok=%d roww=%d al=%d '
         'real=%d posts=%d rst=%d kk=%d\\n", (int)a.bid, (int)c, (int)qn, (int)nb, (int)as, (int)w, '
         '(int)spOK, (int)rowW, (int)al, (int)real, (int)postS, (int)rst, (int)kk); fflush(stderr);')

RE_W = re.compile(r'@@W bid=(-?\d+) c=(-?\d+) qn=(-?\d+) nb=(-?\d+) as=(-?\d+) w=(-?\d+) spok=(-?\d+) '
                  r'roww=(-?\d+) al=(-?\d+) real=(-?\d+) posts=(-?\d+) rst=(-?\d+) kk=(-?\d+)')

# c6 真实形状：n∈[4096,8192)、m>=12288、k∈{9..31, k%8!=0}、!seg、ignSame=0
CASES = [
    ('c6_k17_n8192_m12288', 8192, 12288, 17, 0.126),
    ('c6_k17_n8192_m24576', 8192, 24576, 17, 0.126),
    ('c6_k25_n8192_m24576', 8192, 24576, 25, 0.126),
    ('c6_k31_n8192_m24576', 8192, 24576, 31, 0.126),
    ('c6_k17_n4096_m12288', 4096, 12288, 17, 0.126),
    ('c6_k17_n8192_m24576_r2', 8192, 24576, 17, 2.0),
]


def build_exe(pkg, tag):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX %s' % old[:40]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    assert core.count(ANCH) == 1, 'anchor count %d in %s' % (core.count(ANCH), pkg)
    core = core.replace(ANCH, PRINT)
    for old, new in rs.INJ:
        assert core.count(old) == 1, '%s INJ %s' % (pkg, old[:50])
        core = core.replace(old, new)
    parts = ['// autogen build/v2312_c6qn.py pkg=%s' % pkg,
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


def pct(v, q):
    if not v:
        return 0
    return sorted(v)[min(len(v) - 1, int(q * len(v)))]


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
                print('%-24s %-2s  样本 0 行（锚未命中）' % (name, tag))
                continue
            qn = sum(r0[2] for r0 in rows)
            al = [r0[8] for r0 in rows]
            nb = [r0[3] for r0 in rows]
            rel = [r0[9] for r0 in rows]
            print('%-24s %-2s gold=%-3s 批=%-4d Sqn=%-6d qn: p50=%-3d max=%-3d | al: min=%-3d p50=%-3d max=%-3d '
                  '| real: p50=%-3d | nb: p50=%-2d max=%-2d | as=%s rst=%s kk=%s | spOK=%d/%d rowW=%d postS=%d' % (
                      name, tag, 'OK' if ok else ('BAD' if ok is False else '?'), len(rows), qn,
                      pct([r0[2] for r0 in rows], 0.5), max(r0[2] for r0 in rows),
                      min(al), pct(al, 0.5), max(al), pct(rel, 0.5),
                      pct(nb, 0.5), max(nb), sorted(set(r0[4] for r0 in rows)),
                      sorted(set(r0[11] for r0 in rows)), sorted(set(r0[12] for r0 in rows)),
                      sum(1 for r0 in rows if r0[6] == 1), len(rows),
                      sum(1 for r0 in rows if r0[7] == 1), sum(1 for r0 in rows if r0[10] == 1)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
