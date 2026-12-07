# -*- coding: utf-8 -*-
"""单用例 cells 臂对拍诊断（wroute 自用，只读既有脚本、只写 build/cb01/wroute/）。

`build/_suite_cells.py` 只报告「首个差异 @ offset N」，而 out.txt 是**十进制文本**
（drv.cpp L196-198：先 E 个 o0 值、再 E 个 o1 值，一行内空格分隔）⇒ offset 是字符偏移，
不是槽号。本脚本把它翻成 (plane, row, slot)，并把该行两列逐槽打出来。

用法: python -X utf8 -B build/cb01/wroute/cells_dbg.py <包名> [用例下标] [打印行数]
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
PKG = argv[0] if argv else 'v1280-cellrowdma'
CI = int(argv[1]) if len(argv) > 1 else 7
SHOW = int(argv[2]) if len(argv) > 2 else 4
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, '_cells_dbg')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

CASES = [
    ('cells-c4like-k64',    20000,  6000,  2, 64,  6.0, 'f32', False, False, 400),
    ('cells-c4like-dense64', 20000, 6000,  2, 64,  2.0, 'f32', False, False, 4),
    ('cells-c4like-k8',     16384,  6144,  2, 8,   6.0, 'f32', False, False, 400),
    ('cells-c4like-k128',   24576,  6144,  2, 128, 6.0, 'f32', False, False, 400),
    ('cells-c4like-d3-k32', 20000,  6000,  3, 32,  6.0, 'f32', False, False, 400),
    ('cells-c5like-f16-k64', 61440, 5100,  3, 64,  6.0, 'f16', False, False, 400),
    ('cells-c5like-f16-d2', 61440,  5100,  2, 32,  6.0, 'f16', False, False, 400),
    ('cells-ign-k16',       20000, 20000,  2, 16,  6.0, 'f32', True,  True,  400),
]


def compose(vec, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// 自动生成，勿手改（build/cb01/wroute/cells_dbg.py）  %s  %s' % (PKG, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (PKG, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (PKG, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (PKG, tag))
    return exe


def toks(s):
    return [int(t) for t in s.split()]


def main():
    name, n, m, d, k, r, dt, ign, same, half = CASES[CI]
    print('== %s   pkg=%s  n=%d m=%d d=%d k=%d r=%s dt=%s ign=%s ==' %
          (name, PKG, n, m, d, k, r, dt, ign))
    exA = compose(False, 'A')
    exB = compose(True, 'B')
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
    oA = os.path.join(OUTD, '%s.%s.A.txt' % (PKG, name))
    oB = os.path.join(OUTD, '%s.%s.B.txt' % (PKG, name))
    rA, eA = ab.run(exA, c, oA, 1)
    rB, eB = ab.run(exB, c, oB, 1)
    if rA is None or rB is None:
        raise SystemExit('运行失败 A=%s B=%s' % (eA, eB))
    vA, vB = toks(rA), toks(rB)
    E = m * k
    print('  元素数 A=%d B=%d  期望 2E=%d' % (len(vA), len(vB), 2 * E))
    diffs = [i for i in range(min(len(vA), len(vB))) if vA[i] != vB[i]]
    print('  差异元素数 = %d' % len(diffs))
    if not diffs:
        print('  完全一致')
        return 0
    # 归类：缺写哨兵 777 / -1 / 真 id
    cls = {}
    for i in diffs:
        a_, b_ = vA[i], vB[i]
        key = ('A=%s,B=%s' % ('777' if a_ == 777 else ('-1' if a_ == -1 else 'id'),
                              '777' if b_ == 777 else ('-1' if b_ == -1 else 'id')))
        cls[key] = cls.get(key, 0) + 1
    print('  差异分类:', cls)
    rows = sorted(set(i // k for i in diffs))
    print('  涉及行数 = %d，前 10 行 = %s' % (len(rows), rows[:10]))
    for rr in rows[:SHOW]:
        p0 = 0 if rr * k < E else 1
        base = (p0 * E) + rr * k
        print('  --- row %d plane %d : A vs B ---' % (rr, p0))
        print('    A:', vA[base:base + k])
        print('    B:', vB[base:base + k])
        b1 = ((1 - p0) * E) + rr * k
        print('    A(other plane):', vA[b1:b1 + k])
        print('    B(other plane):', vB[b1:b1 + k])
    return 0


sys.exit(main())
