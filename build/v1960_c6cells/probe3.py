# -*- coding: utf-8 -*-
"""一次性探针 3：把逐格的 `nqc / cnt / 盒` 与 bbox 直接 fprintf 出来（只在本地 TU 里）。

用法： python -X utf8 -B build/v1960_c6cells/probe3.py [k] [n] [m] [r] [half] [bn]
"""
import importlib.util
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v1960-c6-cells', 'op_kernel', 'radius.cpp')
OUTD = os.path.join(HERE, '_out')
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
_spec = importlib.util.spec_from_file_location(
    'ab2dt', os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ab)
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_p3_%d.txt' % os.getpid())

v = [a for a in sys.argv[1:] if not a.startswith('-')]
K = int(v[0]) if v else 10
N = int(v[1]) if len(v) > 1 else 4096
M = int(v[2]) if len(v) > 2 else 12288
R = float(v[3]) if len(v) > 3 else 0.5
HALF = int(v[4]) if len(v) > 4 else 40
BN = int(v[5]) if len(v) > 5 else 1

P_BBOX = ('            // ---------- 5. 逐格：查询表 → 盒过滤/压实 → 精确复核 → 逐槽落盘 ----------',
          '            fprintf(stderr, "BBOX loX=%.6f hiX=%.6f loY=%.6f hiY=%.6f stepX=%.6f stepY=%.6f nvu=%u nqb=%d\\n"'
          '\n                , (double)loX, (double)hiX, (double)loY, (double)hiY, (double)stepX, (double)stepY'
          '\n                , nvu, (int)nqb);\n'
          '            // ---------- 5. 逐格：查询表 → 盒过滤/压实 → 精确复核 → 逐槽落盘 ----------')
P_CNT = ('                if (cnt > (int32_t)radius_c6l::kPack) { return false; }   // 超容 ⇒ 交回旧路',
         '                fprintf(stderr, "CELL %d nqc=%d cnt=%d clo=%.4f,%.4f chi=%.4f,%.4f\\n"'
         '\n                    , (int)cell, (int)nqc, (int)cnt, (double)clo[0], (double)clo[1]'
         '\n                    , (double)chi[0], (double)chi[1]);\n'
         '                if (cnt > (int32_t)radius_c6l::kPack) { return false; }   // 超容 ⇒ 交回旧路')


def main():
    core = ab.SIM.extract_core(KERNEL)
    for (old, new) in (P_BBOX, P_CNT):
        assert core.count(old) == 1, 'anchor: %r' % old[:70]
        core = core.replace(old, new, 1)
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    parts = [ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core, drv]
    tu = os.path.join(OUTD, '_tu_p3.cpp')
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_p3.exe')
    p = ab.subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                          capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('compile fail')
    _nm, case = ab.case_of('p3', N, M, 2, K, R, dtype='f32', seed=7, half=HALF)
    raw, err = ab.run(exe, case, os.path.join(OUTD, '_p3_out.txt'), BN)
    lines = [l for l in err.split('\n') if l.startswith('BBOX') or l.startswith('CELL')]
    print('\n'.join(lines[:60]))
    print('... 共 %d 行诊断；STAT=%s' % (len(lines), ab.parse_stat(err)))


main()
