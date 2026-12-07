# -*- coding: utf-8 -*-
"""`v1601-qvbat` 的 per-core / 计数器验收（AGENTS 红线 20 的实检脚本）。

为什么要单独跑：`_suite_vec.py` / `_suite_cells.py` / `_suite_seg.py` 全部用 `ab.run(..., 1)`，
即 **bn=1**；而判题机 µs 四格是 **blockDim=20**。本包的闸门 `qvT>=2` 依赖每核 `nq`，所以必须
另按真实拓扑跑，并读 shim 打在 stderr 的 ST3/ST2 计数。

⚠️ 本包**故意不减 `GatherMask` 调用次数**（那是 Design B/C，本地 shim 校验不了）⇒
   `gmsk` 与 `cmp` **必须保持 75/75 不变**，这是"唯一变量没跑偏"的正向证据；
   真正的机制指标是 `bar`（`PipeBarrier` 道数）：每查询少一道 `PIPE_V`、每批只留一道 `PIPE_ALL`。

用法： python -X utf8 -B build/cb01/qvs2/pc40.py [子包=v1601-qvbat] [父包=v940-c2vec]
"""
import importlib.util
import io
import os
import re
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
PKG = argv[0] if len(argv) > 0 else 'v1601-qvbat'
PAR = argv[1] if len(argv) > 1 else 'v940-c2vec'

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(ROOT, 'build', 'research', '2dtile', '_suite')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

# 判题形状：c1/c7 = n448 / m75 / k32 / D3（c1 D=3、c7 D=3）。退化覆盖见 AGENTS 要求。
CASES = [
    # name                n    m   d  k    r    dtype ign  same half
    ('c1like-sparse',    448,  75, 3, 32,   6.0, 'f32', False, False, 400),
    ('c1like-dense',     448,  75, 3, 32,   2.0, 'f32', False, False, 4),
    ('c1like-r0',        448,  75, 3, 32,   0.0, 'f32', False, False, 400),
    ('c1like-fullk',     448, 448, 3, 32, 100.0, 'f32', False, True,  4),
    ('c1like-ign',       448, 448, 3, 32,   6.0, 'f32', True,  True,  400),
    ('c1like-d2',        448,  75, 2, 32,   6.0, 'f32', False, False, 400),
    ('c8like-d2-n1024', 1024,  20, 2, 32,   6.0, 'f32', False, False, 400),
]
BNS = [1, 20, 40]


def compose(pkg, tag):
    kernel = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    shim = io.open(ab.SHIM, encoding='utf-8').read()
    drv = '\n'.join(l for l in io.open(ab.DRV, encoding='utf-8').read().split('\n')
                    if 'shim_fp16.h' not in l)
    parts = ['// 自动生成，勿手改（build/cb01/qvs2/pc40.py）  %s  %s' % (pkg, tag),
             ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
             ab.SIM.extract_core(kernel), drv]
    tu = os.path.join(OUTD, '_pc40_%s_%s.cpp' % (pkg, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_pc40_%s_%s.exe' % (pkg, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (pkg, tag))
    return exe


def stats(err):
    d = {}
    for k, pat in (('cmp', r'ST3\s+cmp=(\d+)'), ('gmsk', r'gmsk=(\d+)'),
                   ('cvi', r'cvi=(\d+)'), ('bar', r'ST2[^\n]*bar=(\d+)'),
                   ('gath', r'ST2\s+gath=(\d+)'), ('set', r'STAT[^\n]*set=(\d+)')):
        m = re.search(pat, err or '')
        if m:
            d[k] = int(m.group(1))
    return d


def nq_dist(m, b):
    """与 percore.py 同式：第 i 核拿 [i*m//b, (i+1)*m//b)。"""
    return [(i + 1) * m // b - i * m // b for i in range(b)]


def dist_str(dist):
    from collections import Counter
    c = Counter(dist)
    return '+'.join('%dx%d' % (v, k) for k, v in sorted(c.items(), reverse=True))


def main():
    exeB = compose(PKG, 'B')
    exeP = compose(PAR, 'PB')
    print('== %s vs %s  ·  判题形状 × bn{1,20,40} ==' % (PKG, PAR))
    print('   机制指标 = bar（屏障道数）；gmsk/cmp 必须不变（本包不减 GatherMask 次数）')
    print('  %-18s %-6s %-7s %-13s %-11s %-9s'
          % ('case', 'bn', '字节', 'gmsk 父->子', 'cmp 父->子', 'bar 父->子'))
    bad = 0
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        dist = nq_dist(m, 20)
        assert sum(dist) == m, (name, sum(dist), m)
        for bn in BNS:
            oN = os.path.join(OUTD, '%s.%s.bn%d.NEW.txt' % (PKG, name, bn))
            oO = os.path.join(OUTD, '%s.%s.bn%d.OLD.txt' % (PAR, name, bn))
            rN, eN = ab.run(exeB, c, oN, bn)
            rO, eO = ab.run(exeP, c, oO, bn)
            if rN is None or rO is None:
                print('  %-18s bn=%-3d 运行失败 N=%s O=%s'
                      % (name, bn, str(eN)[:50], str(eO)[:50]))
                bad += 1
                continue
            sN, sO = stats(eN), stats(eO)
            eq = '相同' if rN == rO else '**差异**'
            if rN != rO:
                bad += 1
            print('  %-18s bn=%-3d %-7s %3s->%-3s     %3s->%-3s   %3s->%-3s'
                  % (name, bn, eq,
                     sO.get('gmsk', '-'), sN.get('gmsk', '-'),
                     sO.get('cmp', '-'), sN.get('cmp', '-'),
                     sO.get('bar', '-'), sN.get('bar', '-')))
        print('        ↳ bn=20 每核 nq = %s  Σnq=%d=m  ⇒ 每核批数 1（基线每核 nq 批）'
              % (dist_str(dist), sum(dist)))
    print('')
    print('RESULT: %s   (%d 处不一致 / %d 次运行)'
          % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES) * len(BNS)))
    return 0 if bad == 0 else 1


sys.exit(main())
