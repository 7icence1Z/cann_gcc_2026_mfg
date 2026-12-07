# -*- coding: utf-8 -*-
"""探针：v861-qtile 的 tile 分支在 cells 套件里**到底跑没跑**。

做法：把 `RadiusCellExactSerial`（v848 原路，只有 qt<2 才会进）入口插一条
`if (used > 0) { a.o1[0] += 7; }` 的**故意错误**，再与未插的同包逐字节比。
- 若某用例仍然 A==B ⇒ 该用例**根本没走**逐查询串行回退 ⇒ tile 分支确实执行了；
- 若某用例 A!=B ⇒ 该用例（至少一次 Exact）回退到了串行路。
这样 8/8 的 PASS 就不再是"分支没进"的空转证据。
（只证语义/可达性，不证性能。probe 产物只落 build/qtile2/。）
"""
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
PKG = 'v861-qtile'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(HERE, 'qtile2', 'probe')
os.makedirs(OUTD, exist_ok=True)

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

CASES = [
    ('cells-c4like-k64',     20000,  6000,  2, 64,  6.0, 'f32', False, False, 400),
    ('cells-c4like-dense64', 20000,  6000,  2, 64,  2.0, 'f32', False, False, 4),
    ('cells-c4like-k8',      16384,  6144,  2, 8,   6.0, 'f32', False, False, 400),
    ('cells-c4like-k128',    24576,  6144,  2, 128, 6.0, 'f32', False, False, 400),
    ('cells-c4like-d3-k32',  20000,  6000,  3, 32,  6.0, 'f32', False, False, 400),
    ('cells-c5like-f16-k64', 61440,  5100,  3, 64,  6.0, 'f16', False, False, 400),
    ('cells-c5like-f16-d2',  61440,  5100,  2, 32,  6.0, 'f16', False, False, 400),
    ('cells-ign-k16',        20000, 20000,  2, 16,  6.0, 'f32', True,  True,  400),
]

CORE = ab.SIM.extract_core(KERNEL)
SIG = 'RadiusCellExactSerial(const RadiusCoreArgs'
pos = CORE.index(SIG)
brace = CORE.index('{', pos)
BAD = CORE[:brace+1] + '\n    if (used > 0) { a.o1[0] += 7; }\n' + CORE[brace+1:]
assert BAD != CORE


def compose(core, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    parts = ['// 自动生成，勿手改（build/qtile2_probe.py）  %s  %s' % (PKG, tag),
             ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core, drv]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    print('  编译 OK: %s.exe' % tag)
    return exe


print('== v861 tile 可达性探针（%d 个 cells 用例）==' % len(CASES))
exOk = compose(CORE, 'ok')
exBad = compose(BAD, 'bad')
tiled = 0
rows = []
for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
    o1 = os.path.join(OUTD, '%s.ok.txt' % name)
    o2 = os.path.join(OUTD, '%s.bad.txt' % name)
    r1, e1 = ab.run(exOk, c, o1, 1)
    r2, e2 = ab.run(exBad, c, o2, 1)
    if r1 is None or r2 is None:
        print('  %-22s 运行失败 ok=%s bad=%s' % (name, e1, e2))
        rows.append((name, 'RUNFAIL'))
        continue
    same_all = (r1 == r2)
    if same_all:
        tiled += 1
    rows.append((name, 'tile(无回退)' if same_all else '回退过串行'))
    print('  %-22s 回退探针 A==B: %-5s ⇒ %s' % (name, same_all, rows[-1][1]))

print('')
print('tile 分支确实执行的用例: %d / %d' % (tiled, len(CASES)))
print('RESULT: %s' % ('TILE REACHABLE' if tiled == len(CASES) else
                      ('PARTIAL' if tiled else 'TILE NEVER RAN')))
with io.open(os.path.join(OUTD, 'probe_result.txt'), 'w', encoding='utf-8', newline='\n') as f:
    f.write('\n'.join('%s\t%s' % x for x in rows) + '\n')
    f.write('tiled=%d/%d\n' % (tiled, len(CASES)))
