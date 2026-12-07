# -*- coding: utf-8 -*-
"""v840 本地结构计数器探针（`build/cloud24_mk840*` 允许新建区内）。

只做一件事：用 `build/research/2dtile/` 同一套 shim（伪 UB + 伪向量 API，**无流水/无时序模型**）
把 <包名> 的 A 列（标量链）与 B 列（向量臂）各跑一遍，把桩里的**结构性计数器**打出来：

    vec = 向量指令调用次数      bar = PipeBarrier 次数      get = 标量 GetValue(UB) 次数
    gath = GatherMask 次数      cmp = CompareScalar 次数    set = 标量 SetValue 次数
    writeCalls = 标量 GM 存次数（wrmCalls）

⚠️ 这些数字**不是时间**、**不是真机读数**。它们只回答一个结构问题：
   行批之后，每一条查询的"固定开销"（bar / cmp / gath / V→S 等待）到底降了多少倍。
   本机无 NPU、无 CANN ⇒ 任何 µs 都不许从这里推。

用法: python -X utf8 -B build/cloud24_mk840_probe.py <包名>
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

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
PKG = argv[0] if argv else 'v840-rowbatch'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'research', '2dtile', '_suite_cells')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_pcase_%d.txt' % os.getpid())

CASES = [
    ('cells-c4like-k64',    20000,  6000,  2, 64,  6.0, 'f32', False, False, 400),
    ('cells-c4like-dense64', 20000, 6000,  2, 64,  2.0, 'f32', False, False, 4),
    ('cells-c4like-k8',     16384,  6144,  2, 8,   6.0, 'f32', False, False, 400),
    ('cells-c4like-k128',   24576,  6144,  2, 128, 6.0, 'f32', False, False, 400),
    ('cells-c4like-d3-k32', 20000,  6000,  3, 32,  6.0, 'f32', False, False, 400),
    ('cells-c5like-f16-k64', 61440, 5100,  3, 64,  6.0, 'f16', False, False, 400),
    ('cells-c5like-f16-d2', 61440, 5100,  2, 32,  6.0, 'f16', False, False, 400),
    ('cells-ign-k16',       20000, 20000,  2, 16,  6.0, 'f32', True,  True,  400),
    # ---- 以下是本包自己补的加严形状（`_suite_cells.py` 没有；都走 A/B 逐字节对拍）----
    # 目的：逼出"顶满 K"与"行批边界"的组合——行批最容易错的地方是某行先满、同批别的行没满。
    ('x-f16d2-k4-fill',     61440, 5100,  2, 4,   6.0, 'f16', False, False, 400),
    ('x-f16d3-k8-fill',     61440, 5100,  3, 8,   6.0, 'f16', False, False, 400),
    ('x-f32d2-k8-fill',     20000, 6000,  2, 8,   6.0, 'f32', False, False, 400),
    ('x-ign-k64-fill',      20000, 20000, 2, 64,  6.0, 'f32', True,  True,  400),
    ('x-f32d3-k1',          24576, 6144,  3, 1,   6.0, 'f32', False, False, 400),
    ('x-smalln-k64',        2048,  512,   2, 64,  6.0, 'f32', False, False, 400),
    ('x-dense-k8-fill',     20000, 6000,  2, 8,   2.0, 'f32', False, False, 4),
    ('x-ign-f16-k32',       20000, 20000, 2, 32,  6.0, 'f16', True,  True,  400),
]

KEYS = ('vec', 'bar', 'get', 'gath', 'cmp', 'set', 'wrmCalls')


def compose(vec, tag):
    shim = io.open(ab.SHIM, encoding='utf-8').read()
    drv = io.open(ab.DRV, encoding='utf-8').read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// 自动生成，勿手改（build/cloud24_mk840_probe.py）  %s  %s' % (PKG, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim, 'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_ptu_%s_%s.cpp' % (PKG, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_p%s_%s.exe' % (PKG, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (PKG, tag))
    return exe


def stats(err):
    d = {}
    for ln in err.split('\n'):
        for pre in ('STAT ', 'ST2 ', 'ST3 '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    k, v = it.split('=') if '=' in it else (it, '0')
                    try:
                        d[k] = int(v)
                    except ValueError:
                        pass
    return d


def main():
    print('== 结构计数器探针：%s  （伪 UB，**无流水模型** ⇒ 不是时间）==' % PKG)
    exA = compose(False, 'A')
    exB = compose(True, 'B')
    print('%-24s %-6s %s' % ('case', 'A==B', '  '.join('%-22s' % k for k in ('A:' + '/'.join(KEYS), 'B:' + '/'.join(KEYS)))))
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                           same=same, half=half)
        rA, eA = ab.run(exA, c, os.path.join(OUTD, 'p.%s.A.txt' % name), 1)
        rB, eB = ab.run(exB, c, os.path.join(OUTD, 'p.%s.B.txt' % name), 1)
        sa, sb = stats(eA), stats(eB)
        if '--all' in sys.argv:
            ka = sorted(sb)
            print('%-24s %-6s  %s' % (name, rA == rB,
                                      ' '.join('%s=%d' % (k, sb[k]) for k in ka if sb[k])))
            continue
        print('%-24s %-6s A=%s   B=%s' % (
            name, rA == rB,
            '/'.join(str(sa.get(x, -1)) for x in KEYS),
            '/'.join(str(sb.get(x, -1)) for x in KEYS)))
    print('')
    print('口径：m 行查询全在一个 block 里跑完（bn=1）⇒ 每行平均 = 计数 / m。')


sys.exit(main())
