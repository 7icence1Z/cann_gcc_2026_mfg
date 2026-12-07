# -*- coding: utf-8 -*-
"""一次性判定：把新 `Cast` 整条删掉后输出会不会变。

  删掉 Cast ⇒ `rawYf`（= oRAWH）里留着第 3 步 `Cast(raw, rawH, …)` 的**旧内容**（x 的 fp16 位型）。
  若批循环真的读 `rawYf`（即 `yUb` 分支），y 就变成 x ⇒ 距离全变 ⇒ **输出必变**；
  若输出不变 ⇒ 批循环没读 `rawYf` ⇒ 本发那两行在本地这个用例上是死码。
这是"机制真执行"的**最强单点证据**（不依赖任何计数器）。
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
spec = importlib.util.spec_from_file_location(
    'ab2dt', os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
OUT = os.path.join(HERE, '_mech')
ab.CASE = os.path.join(OUT, '_case_nc.txt')
PKG = 'v2054-us4-ycast'
K = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')

txt = io.open(K, encoding='utf-8', newline='').read()
a1 = '        Cast(rawYf, rawYh, RoundMode::CAST_NONE, (int32_t)ynd);\n'
assert txt.count(a1) == 1
nc = txt.replace(a1, '        (void)rawYh;   // PROBE: 删掉 Cast，rawYf 里留着第 3 步的旧内容\n')
d = os.path.join(HERE, '_probe')
os.makedirs(d, exist_ok=True)
knc = os.path.join(d, 'radius_nocast.cpp')
io.open(knc, 'w', encoding='utf-8', newline='\n').write(nc)

with io.open(ab.SHIM, encoding='utf-8') as _f:
    pass
sys.path.insert(0, HERE)
import _mk_tu  # noqa: E402

ex_new = _mk_tu.compose('new2', K)
ex_nc = _mk_tu.compose('nocast', knc)


def mk(n, m, d, k, r, dt, px, py, name, half=4):
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    rng = ab.np.random.default_rng(seed)
    gx = ab.cloud(rng, n, d, half)
    gy = ab.cloud(rng, m, d, half)
    return ab.REF._mk_case(gx, gy, r, k, px, py, ignore_same=False, dtype=dt)


CASES = [
    ('f16-d3-single', 448, 75, 3, 32, 'f16', [0, 448], [0, 38, 75]),
    ('f16-d2-single', 448, 30, 2, 32, 'f16', [0, 224, 448], [0, 15, 30]),
    ('f16-d2-onebatch', 448, 30, 2, 32, 'f16', [0, 448], [0, 30]),
]
for (name, n, m, d, k, dt, px, py) in CASES:
    c = mk(n, m, d, k, 100.0, dt, px, py, name)
    for bn in (20, 40):
        r = {}
        for tag, exe in (('NEW', ex_new), ('NOCAST', ex_nc)):
            o = os.path.join(OUT, '_nc_%s_%d_%s.txt' % (name, bn, tag))
            raw, err = ab.run(exe, c, o, bn)
            if raw is None:
                print(name, bn, tag, '失败', err)
                r[tag] = None
            else:
                r[tag] = (raw, ab.parse_stat(err).get('vec', -1))
        if r.get('NEW') and r.get('NOCAST'):
            print('  %-16s bn=%-2d 删 Cast 后输出变化: %-5s   取到 hits: NEW=%d NOCAST=%d'
                  % (name, bn, r['NEW'][0] != r['NOCAST'][0],
                     r['NEW'][0].count(b'-1'), r['NOCAST'][0].count(b'-1')))
