# -*- coding: utf-8 -*-
"""[v1032] 定位 cells 对拍失败（按 drv 的真实文件布局：首行 E，然后 E 个 o0，然后 E 个 o1）。"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v1032-cellgroup'
CASE = sys.argv[2] if len(sys.argv) > 2 else 'cells-c4like-k64'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(HERE, 'research', '2dtile', '_dbg1032')
os.makedirs(OUTD, exist_ok=True)

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case.txt')

CASES = {
    'cells-c4like-k64': (20000, 6000, 2, 64, 6.0, 'f32', False, False, 400),
    'cells-c4like-k8': (16384, 6144, 2, 8, 6.0, 'f32', False, False, 400),
    'cells-ign-k16': (20000, 20000, 2, 16, 6.0, 'f32', True, True, 400),
    'cells-c4like-d3-k32': (20000, 6000, 3, 32, 6.0, 'f32', False, False, 400),
    'cells-c5like-f16-k64': (61440, 5100, 3, 64, 6.0, 'f16', False, False, 400),
    'cells-c5like-f16-d2': (61440, 5100, 2, 32, 6.0, 'f16', False, False, 400),
}


def compose(vec, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    parts = ['// dbg', ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
             'using namespace AscendC;',
             '#define RADIUS_HAVE_VEC 1' if vec else '// A',
             core, drv]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (PKG, tag))
    io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (PKG, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        print((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('compile fail ' + tag)
    return exe


def load(path):
    txt = io.open(path, encoding='utf-8', errors='replace').read().split()
    E = int(txt[0])
    o0 = [int(v) for v in txt[1:1 + E]]
    o1 = [int(v) for v in txt[1 + E:1 + 2 * E]]
    return E, o0, o1


name = CASE
n, m, d, k, r, dt, ign, same, half = CASES[name]
exA = compose(False, 'A')
exB = compose(True, 'B')
seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
_nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
pA = os.path.join(OUTD, 'a.txt')
pB = os.path.join(OUTD, 'b.txt')
rA, eA = ab.run(exA, c, pA, 1)
rB, eB = ab.run(exB, c, pB, 1)
print('--- A stderr ---')
for l in (eA or '').split('\n'):
    if l.strip() and not l.startswith('DBG'):
        print('  ' + l)
print('--- B stderr ---')
for l in (eB or '').split('\n'):
    if l.strip() and not l.startswith('DBG'):
        print('  ' + l)
EA, a0, a1 = load(pA)
EB, b0, b1 = load(pB)
print('E=%d/%d  k=%d m=%d' % (EA, EB, k, m))
bad = [j for j in range(EA) if a0[j] != b0[j] or a1[j] != b1[j]]
print('差异槽数 = %d / %d' % (len(bad), EA))
qs = sorted({j // k for j in bad})
print('受影响查询数 = %d  前 10 = %s' % (len(qs), qs[:10]))
if bad:
    q = qs[0]
    print('q=%d' % q)
    for tag, o0, o1 in (('A', a0, a1), ('B', b0, b1)):
        pairs = [(o0[q * k + s], o1[q * k + s]) for s in range(k)]
        print('  %s 前 6 对 = %s' % (tag, pairs[:6]))
        print('  %s 末 3 对 = %s' % (tag, pairs[-3:]))
        print('  %s 非(-1,-1) 槽数 = %d   o0 值域 = [%d,%d]  o1 值域 = [%d,%d]'
              % (tag, sum(1 for x, y in pairs if not (x == -1 and y == -1)),
                 min(o0[q * k:q * k + k]), max(o0[q * k:q * k + k]),
                 min(o1[q * k:q * k + k]), max(o1[q * k:q * k + k])))
# 全表统计：B 里仍是 424242 的槽（= 完全没被写）有多少
print('B 中仍为 424242 的 o0 槽 = %d / %d' % (sum(1 for v in b0 if v == 424242), EA))
print('A 中仍为 424242 的 o0 槽 = %d / %d' % (sum(1 for v in a0 if v == 424242), EA))
print('B 中仍为 777 的槽 = %d' % sum(1 for v in b0 if v == 777))
# 若集合相同只是顺序不同 ⇒ 排序后比
nset = 0
ndiff = 0
for q in qs[:300]:
    sa = sorted(a1[q * k:q * k + k])
    sb = sorted(b1[q * k:q * k + k])
    if sa == sb:
        nset += 1
    else:
        ndiff += 1
print('受影响查询中：命中集合相同(仅顺序不同) = %d，集合不同 = %d  (样本 ≤300)' % (nset, ndiff))
