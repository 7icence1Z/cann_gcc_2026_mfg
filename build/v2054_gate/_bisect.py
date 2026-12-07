# -*- coding: utf-8 -*-
"""二分探针：`RadiusSmallDirect` 在本机这些用例上**到底走到哪一行才 decline**。

手法：在候选锚点前插 `return true;`（声明"我处理了"却一个槽都不写）。
  · 输出变化 ⇒ 该函数**执行到过**这一行（并且原本就会被它 return true 接管）；
  · 输出不变 ⇒ 在这一行之前就已经 `return false` 掉头了。
不依赖任何计数器（`shim` 的 `Cast(half→float)` 不计数，`STAT vec` 对这件事是瞎的）。
"""
import importlib.util
import io
import os
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
import _mk_tu  # noqa: E402

ab = _mk_tu.ab
OUT = os.path.join(HERE, '_mech')
PROBE = os.path.join(HERE, '_probe')
os.makedirs(PROBE, exist_ok=True)
ab.CASE = os.path.join(OUT, '_case_bisect.txt')
K = os.path.join(ROOT, 'ops', 'radius', 'v2054-us4-ycast', 'op_kernel', 'radius.cpp')
base = io.open(K, encoding='utf-8', newline='').read()

ANCHORS = [
    ('A1 入口闸后', '    const int64_t sLo = qs0 * kk;\n'),
    ('A2 容量闸后', '    constexpr uint32_t NB = 2048u;\n'),
    ('A3 对齐闸后', '    constexpr uint32_t YN = 384u;\n'),
    ('A4 ynd 前', '    const uint32_t ynd = (uint32_t)(nq * (int64_t)DD);\n'),
    ('A5 新 Cast 前', '    //   ===== [v2054 · µs4 唯一变量]'),
    ('A6 解交错前', '    //   ===== [v2006 · 动作 4] 解交错'),
    ('A7 批循环内', '    int64_t qseg = nq;      // 本段的查询上界（相对 `qs0`）\n'),
]


def mk(n, m, d, k, r, dt, px, py, name, half=4):
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    rng = ab.np.random.default_rng(seed)
    gx = ab.cloud(rng, n, d, half)
    gy = ab.cloud(rng, m, d, half)
    return ab.REF._mk_case(gx, gy, r, k, px, py, ignore_same=False, dtype=dt)


CASES = [
    ('f16-d3-single', 448, 75, 3, 32, 'f16', [0, 448], [0, 38, 75], 20),
    ('f16-d2-single', 448, 30, 2, 32, 'f16', [0, 224, 448], [0, 15, 30], 20),
]

ex_base = _mk_tu.compose('bis_base', K)
outs = {}
for (name, n, m, d, k, dt, px, py, bn) in CASES:
    c = mk(n, m, d, k, 100.0, dt, px, py, name)
    o = os.path.join(OUT, '_bis_%s_base.txt' % name)
    raw, err = ab.run(ex_base, c, o, bn)
    outs[name] = (c, raw)
    print('  %-16s bn=%d baseline 已跑（hits 槽数=%d）' % (name, bn, raw.count(b'-1')))

for (label, anchor) in ANCHORS:
    assert base.count(anchor) == 1, '%s 锚点不唯一: %d' % (label, base.count(anchor))
    txt = base.replace(anchor, '    return true;   // PROBE\n' + anchor)
    kp = os.path.join(PROBE, 'radius_%s.cpp' % label.split()[0])
    io.open(kp, 'w', encoding='utf-8', newline='\n').write(txt)
    ex = _mk_tu.compose('bis_' + label.split()[0], kp)
    line = '  %-14s' % label
    for (name, n, m, d, k, dt, px, py, bn) in CASES:
        c, ref = outs[name]
        o = os.path.join(OUT, '_bis_%s_%s.txt' % (name, label.split()[0]))
        raw, err = ab.run(ex, c, o, bn)
        line += '   %s:%s' % (name, '执行到过' if raw != ref else '此前已 decline')
    print(line)
