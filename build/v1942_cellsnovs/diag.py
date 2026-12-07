# -*- coding: utf-8 -*-
"""诊断：把 `_suite_cells.py` 的 8 个用例逐列单跑，打印返回码 / stderr / 首个差异。

不修改任何冻结脚本；只读 `_suite_cells.py` 的 CASES 常量（复制一份到这里）。

用法: python -X utf8 -B build/v1942_cellsnovs/diag.py <包名> [用例名子串]
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
PKG = argv[0] if argv else 'v1942-cells-novs'
ONLY = argv[1] if len(argv) > 1 else None
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, '_diag')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case.txt')

CASES = [
    ('cells-c4like-k64',     20000,  6000,  2,  64, 6.0, 'f32', False, False, 400),
    ('cells-c4like-dense64', 20000,  6000,  2,  64, 2.0, 'f32', False, False,   4),
    ('cells-c4like-k8',      16384,  6144,  2,   8, 6.0, 'f32', False, False, 400),
    ('cells-c4like-k128',    24576,  6144,  2, 128, 6.0, 'f32', False, False, 400),
    ('cells-c4like-d3-k32',  20000,  6000,  3,  32, 6.0, 'f32', False, False, 400),
    ('cells-c5like-f16-k64', 61440,  5100,  3,  64, 6.0, 'f16', False, False, 400),
    ('cells-c5like-f16-d2',  61440,  5100,  2,  32, 6.0, 'f16', False, False, 400),
    ('cells-ign-k16',        20000, 20000,  2,  16, 6.0, 'f32', True,  True,  400),
]


def compose(vec, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// 自动生成（build/v1942_cellsnovs/diag.py）  %s  %s' % (PKG, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (tag, os.getpid()))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (tag, os.getpid()))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (PKG, tag))
    return exe


def main():
    exA = compose(False, 'A')
    exB = compose(True, 'B')
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
        if ONLY and ONLY not in name:
            continue
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        ab.REF.dump_case(c, ab.CASE)
        res = {}
        for tag, exe in (('A', exA), ('B', exB)):
            out = os.path.join(OUTD, '%s.%s.txt' % (name, tag))
            rsub = subprocess.run([exe, ab.CASE, out, '1', '1', '0', '0', '0'],
                                  capture_output=True, text=True, encoding='utf-8',
                                  errors='replace')
            err = (rsub.stderr or '').strip()
            raw = None
            if rsub.returncode == 0:
                with io.open(out, 'rb') as f:
                    raw = f.read()
            res[tag] = (rsub.returncode, err, raw)
        rcA, errA, rA = res['A']
        rcB, errB, rB = res['B']
        verdict = 'OK'
        note = ''
        if rcA != 0 or rcB != 0:
            verdict = 'RUNFAIL'
        elif rA != rB:
            verdict = 'DIFF'
            note = ' @ %d' % next((t for t in range(min(len(rA), len(rB))) if rA[t] != rB[t]),
                                  min(len(rA), len(rB)))
        print('%-22s %-8s%s' % (name, verdict, note))
        for tag, (rc, er, _raw) in (('A', res['A']), ('B', res['B'])):
            print('    %s rc=%d  %s' % (tag, rc, er.replace('\n', ' | ')))
    return 0


sys.exit(main())
