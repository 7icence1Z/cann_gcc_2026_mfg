# -*- coding: utf-8 -*-
"""T105b · c6 输出区**分配器三态**实测（v2265 底座）。

读 `L4319 stB = stBc; kScal = (kW && !stg); picked = true;` 处的真值：
  G, C, hInO1, qInO0, kScal, stB, gO, hB, plA, qStep, qs, nqA, npA, kW, rst, kk, m, n
判据：
  kScal=1 ⇒ 走 `RADIIUS_ROWSCAL` 标量写（我 T105b 想砍的目标）
  kScal=0 ⇒ 已走 `GatherMask+Cast+DataCopyPad` 向量写（那标量账要从别处找）

用法：python -B build\\v2319_c6alloc.py [包名]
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
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2265-c5-postS-ign'
OUT = os.path.join(ROOT, 'build', 'v2319_alloc_out', PKG)
os.makedirs(OUT, exist_ok=True)

ANCH = 'stB = stBc; kScal = (kW && !stg); picked = true;'
PRINT = (ANCH + '\n'
         '                                fprintf(stderr, "@@A bid=%d kk=%d rst=%d kW=%d m=%d n=%d '
         'G=%d C=%d hO1=%d qIn0=%d kScal=%d stB=%llu gO=%llu hB=%llu plA=%llu qStep=%llu qs=%d '
         'nqA=%d npA=%d a0=%llu slack=%lld\\n",'
         ' (int)a.bid, (int)kk, (int)rst, (int)kW, (int)m, (int)a.n, (int)gsC[ci], (int)cp,'
         ' (int)hO1c, (int)qs, (int)(kW && !stg), (unsigned long long)stBc,'
         ' (unsigned long long)gO, (unsigned long long)hB, (unsigned long long)plA,'
         ' (unsigned long long)qStep, (int)qs, (int)nqA, (int)npA,'
         ' (unsigned long long)a0, (long long)((long long)gO - (long long)a0)); fflush(stderr);')
RE_A = re.compile(r'@@A bid=(-?\d+) kk=(-?\d+) rst=(-?\d+) kW=(-?\d+) m=(-?\d+) n=(-?\d+) G=(-?\d+) '
                  r'C=(-?\d+) hO1=(-?\d+) qIn0=(-?\d+) kScal=(-?\d+) stB=(\d+) gO=(\d+) hB=(\d+) '
                  r'plA=(\d+) qStep=(\d+) qs=(-?\d+) nqA=(-?\d+) npA=(-?\d+) a0=(\d+) slack=(-?\d+)')

CASES = [
    ('c6_k17_n8192_m12288', 8192, 12288, 17, 0.126),
    ('c6_k17_n8192_m16384', 8192, 16384, 17, 0.126),
    ('c6_k17_n8192_m24576', 8192, 24576, 17, 0.126),
    ('c6_k25_n8192_m24576', 8192, 24576, 25, 0.126),
    ('c6_k31_n8192_m24576', 8192, 24576, 31, 0.126),
    ('c6_k17_n4096_m12288', 4096, 12288, 17, 0.126),
]


def build_exe():
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX %s' % old[:40]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp'))
    n = core.count(ANCH)
    assert n == 1, 'anchor %d' % n
    core = core.replace(ANCH, PRINT)
    for old, new in rs.INJ:
        assert core.count(old) == 1, 'INJ %s' % old[:50]
        core = core.replace(old, new)
    parts = ['// autogen build/v2319_c6alloc.py pkg=%s' % PKG,
             '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
             rs.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             '#define V2202_SHIM_INLINED 1', rs.SHIMBASE, rs.SHIMTXT,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core,
             rs.RUNTIME, drv + rs.DUMP]
    tu = os.path.join(OUT, '_tu.cpp')
    exe = os.path.join(OUT, '_probe.exe')
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        errs = [l for l in ((p.stdout or '') + (p.stderr or '')).split('\n') if 'error:' in l]
        sys.stderr.write('\n'.join(errs[:10]) + '\n')
        raise SystemExit('编译失败')
    return exe, n


def main():
    exe, hit = build_exe()
    print('包=%s  锚命中=%d  编译 OK' % (PKG, hit))
    for name, n, m, k, r in CASES:
        case = ab.case_of(name, n, m, 2, k, r, ign=False, dtype='f32',
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 11,
                          nohit=False, same=False, bx=1, by=1, half=400)[1]
        out = os.path.join(OUT, 'x_%s.txt' % name)
        raw, err = ab.run(exe, case, out, 40)
        ok = rs.cmp_gold(raw, case)[0] if raw is not None else None
        rows = [tuple(int(x) for x in mt.groups()) for mt in RE_A.finditer(err or '')]
        if not rows:
            print('%-22s gold=%-4s 0 行' % (name, 'OK' if ok else '?'))
            continue
        km = sorted(set(x[10] for x in rows))
        print('%-22s gold=%-4s 核=%-2d kScal=%s G=%s C=%s hO1=%s qIn0=%s qs=%s stB=%s gO=%s '
              'hB=%s slack min=%d' % (
                  name, 'OK' if ok else ('BAD' if ok is False else '?'), len(rows),
                  km, sorted(set(x[6] for x in rows)), sorted(set(x[7] for x in rows)),
                  sorted(set(x[8] for x in rows)), sorted(set(x[9] for x in rows)),
                  sorted(set(x[16] for x in rows)), sorted(set(x[11] for x in rows)),
                  sorted(set(x[12] for x in rows)), sorted(set(x[13] for x in rows)),
                  min(x[20] for x in rows)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
