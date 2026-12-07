# -*- coding: utf-8 -*-
"""三方差分：基线 v940-c2vec  vs  v1619-fillburn(FILL_BURN=32)  vs  同源 FILL_BURN=0。

目的（NOTES §5 二阶检查）：
  ① 把 FILL_BURN 改 0（纯文本替换、只这一处）后，输出必须与基线**逐字节相同**
     ⇒ 说明烧的那段代码本身一个输出字节都不碰（burn 是时间项，不是语义项）；
  ② 带着 FILL_BURN=32 的真包输出也必须与基线逐字节相同（不只是它自己 A==B）。
三列全部编译成**向量列**（同 `_suite_vec.py` 的 B 列口径），跑同一套用例。

用例 = `build/_suite_vec.py` 的 29 条（bn=1）+ `build/v1032_pc.py` 的 8 条（bn=40，判题拓扑）。

用法: python -X utf8 -B build/fillburn/cmp3.py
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
OUTD = os.path.join(HERE, 'tmp')
os.makedirs(OUTD, exist_ok=True)

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

BASE = os.path.join(ROOT, 'ops', 'radius', 'v940-c2vec', 'op_kernel', 'radius.cpp')
PKG = os.path.join(ROOT, 'ops', 'radius', 'v1619-fillburn', 'op_kernel', 'radius.cpp')

# ---- 用例表（逐字抄自冻结脚本，见文件头） ----
SUITE = [
    ('n256-d2-k8',         256,   33,  2, 8,  6.0,  'f32', False, False, 400),
    ('n257-d3-k32',        257,   97,  3, 32, 6.0,  'f32', False, False, 400),
    ('n1025-d2-k8',        1025,  33,  2, 8,  6.0,  'f32', False, False, 400),
    ('n1025-d3-k8',        1025,  33,  3, 8,  6.0,  'f32', False, False, 400),
    ('n1025-d3-f16-k32',   1025,  97,  3, 32, 6.0,  'f16', False, False, 400),
    ('n2048-d2-k8',        2048,  33,  2, 8,  6.0,  'f32', False, False, 400),
    ('n2049-d2-k16',       2049,  33,  2, 16, 6.0,  'f32', False, False, 400),
    ('n4097-d2-k8',        4097,  40,  2, 8,  6.0,  'f32', False, False, 400),
    ('n4097-d3-k8',        4097,  40,  3, 8,  6.0,  'f32', False, False, 400),
    ('n4097-d2-f16-k8',    4097,  40,  2, 8,  6.0,  'f16', False, False, 400),
    ('n4097-d3-k64',       4097,  40,  3, 64, 6.0,  'f32', False, False, 400),
    ('n16385-d2-k32',      16385, 33,  2, 32, 6.0,  'f32', False, False, 400),
    ('dense-d2-n4097',     4097,  33,  2, 8,  2.0,  'f32', False, False, 4),
    ('dense-d3-n1025',     1025,  97,  3, 8,  2.0,  'f32', False, False, 4),
    ('dense-f16-d2-n4097', 4097,  33,  2, 8,  2.0,  'f16', False, False, 4),
    ('fullk8-d2-n4097',    4097,  4097, 2, 8, 100.0, 'f32', False, True,  4),
    ('fullk64-d3-n1025',   1025,  1025, 3, 64, 100.0, 'f32', False, True,  4),
    ('r0-d2-n4097',        4097,  40,  2, 8,  0.0,  'f32', False, False, 400),
    ('r0-d3-n1025',        1025,  97,  3, 8,  0.0,  'f32', False, False, 400),
    ('ign-d2-n1025',       1025,  1025, 2, 16, 6.0, 'f32', True,  True,  400),
    ('ign-d3-n1025-f16',   1025,  1025, 3, 8,  6.0, 'f16', True,  True,  400),
    ('f16-d3-n4097-k32',   4097,  97,  3, 32, 6.0,  'f16', False, False, 400),
    ('f16-d2-n2049-k4',    2049,  33,  2, 4,  6.0,  'f16', False, False, 400),
    ('sparse-k64-d2-n2049',  2049, 33, 2, 64, 6.0,  'f32', False, False, 400),
    ('sparse-k128-d2-n2049', 2049, 33, 2, 128, 6.0, 'f32', False, False, 400),
    ('m75-k64-d2-n256',    256,  75,  2, 64, 6.0,  'f32', False, False, 400),
    ('m75-k128-d2-n256',   256,  75,  2, 128, 6.0, 'f32', False, False, 400),
    ('packmix-d2-n4097',   4097, 33,  2, 16, 6.0, 'f32', False, False, 200),
    ('packofl-d2-n4097',   4097, 33,  2, 16, 6.0, 'f32', False, False, 100),
]
PC = [
    ('cells-c4like-k64',    20000,  6000,  2, 64,  6.0, 'f32', False, False, 400),
    ('cells-c4like-dense64', 20000, 6000,  2, 64,  2.0, 'f32', False, False, 4),
    ('cells-c4like-k8',     16384,  6144,  2, 8,   6.0, 'f32', False, False, 400),
    ('cells-c4like-k128',   24576,  6144,  2, 128, 6.0, 'f32', False, False, 400),
    ('cells-c4like-d3-k32', 20000,  6000,  3, 32,  6.0, 'f32', False, False, 400),
    ('cells-c5like-f16-k64', 61440, 5100,  3, 64,  6.0, 'f16', False, False, 400),
    ('cells-c5like-f16-d2', 61440,  5100,  2, 32,  6.0, 'f16', False, False, 400),
    ('cells-ign-k16',       20000, 20000,  2, 16,  6.0, 'f32', True,  True,  400),
]


def build(tag, core_src):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    parts = [
        '// 自动生成，勿手改（build/fillburn/cmp3.py）  %s' % tag,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim, 'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core_src, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    return exe


def main():
    pkg_txt = io.open(PKG, encoding='utf-8', newline='').read()
    n = pkg_txt.count('constexpr int FILL_BURN = 32;')
    assert n == 1, n
    zero_txt = pkg_txt.replace('constexpr int FILL_BURN = 32;', 'constexpr int FILL_BURN = 0;')
    k0 = os.path.join(OUTD, 'k_burn0.cpp')
    with io.open(k0, 'w', encoding='utf-8', newline='\n') as f:
        f.write(zero_txt)
    core_base = ab.SIM.extract_core(BASE)
    core_b32 = ab.SIM.extract_core(PKG)
    core_b0 = ab.SIM.extract_core(k0)
    assert 'FILL_BURN = 0;' in core_b0 and 'FILL_BURN = 0;' not in core_b32
    ex_base = build('base', core_base)
    ex_b0 = build('burn0', core_b0)
    ex_b32 = build('burn32', core_b32)
    print('三列编译 OK: base / burn0 / burn32')

    bad = 0
    rows = []
    for tag, lst, bn in (('suite', SUITE, 1), ('pc', PC, 40)):
        for (name, n_, m_, d, k, r, dt, ign, same, half) in lst:
            seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
            _nm, c = ab.case_of(name, n_, m_, d, k, r, ign=ign, dtype=dt, seed=seed,
                                same=same, half=half)
            outs = {}
            for lbl, ex in (('base', ex_base), ('b0', ex_b0), ('b32', ex_b32)):
                o = os.path.join(OUTD, '%s.%s.%s.txt' % (tag, name, lbl))
                rr, ee = ab.run(ex, c, o, bn)
                if rr is None:
                    print('  [FAIL] %-22s %s 运行失败 %s' % (name, lbl, ee[:100]))
                    bad += 1
                    outs[lbl] = None
                else:
                    outs[lbl] = rr
            if outs['base'] is None or outs['b0'] is None or outs['b32'] is None:
                continue
            e0 = (outs['base'] == outs['b0'])
            e32 = (outs['base'] == outs['b32'])
            if not e0 or not e32:
                bad += 1
            rows.append((tag, name, len(outs['base']), e0, e32))
            print('  %-4s %-22s 字节=%-9d base==burn0:%-5s base==burn32:%-5s'
                  % (tag, name, len(outs['base']), e0, e32))
    print('')
    print('用例数 %d，不一致 %d' % (len(rows), bad))
    print('RESULT: %s' % ('PASS' if bad == 0 and len(rows) == len(SUITE) + len(PC) else 'FAIL'))
    return 0 if (bad == 0 and len(rows) == len(SUITE) + len(PC)) else 1


sys.exit(main())
