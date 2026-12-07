# -*- coding: utf-8 -*-
"""一次性探针：确认两个"计数没变"的用例到底有没有进 cells 臂。

做法：把本包 kernel 复制一份到 `_probe_kernel.cpp`，只把 `RadiusRunRange` 里
`if (a.bx == 1 && a.by == 1 && armWorth && ...)` 的 cells 臂**强制关掉**
（`if (false && ...)`），再跑同两个用例，比 `GatherMask` 计数：
  · 计数**不变** ⇒ 原跑就没进 cells 臂（本包与父包在那两格逐字节同路，符合预期）；
  · 计数**变化** ⇒ 原跑进了 cells 臂，只是收尾快路被 `cleanSinglePass` 拦下。
"""
import importlib.util
import io
import os
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
OUTD = os.path.join(HERE, '_probe')
os.makedirs(OUTD, exist_ok=True)

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

KERN = os.path.join(ROOT, 'ops', 'radius', 'v1980-cells-pipesplit', 'op_kernel', 'radius.cpp')
with io.open(KERN, encoding='utf-8', newline='') as f:
    txt = f.read()
OLD = 'if (a.bx == 1 && a.by == 1 && armWorth &&'
assert txt.count(OLD) == 1
probe = txt.replace(OLD, 'if (false && a.bx == 1 && a.by == 1 && armWorth &&')
P = os.path.join(OUTD, '_probe_kernel.cpp')
with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(probe)


def build(kern_path, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kern_path)
    parts = ['// probe', ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core, drv]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = ab.subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                          capture_output=True, text=True, encoding='utf-8', errors='replace')
    assert p.returncode == 0, (p.stdout or '') + (p.stderr or '')
    return exe


def st(err):
    d = {}
    for ln in (err or '').split('\n'):
        t = ln.strip()
        if t.split(' ')[0] in ('STAT', 'ST2', 'ST3'):
            for it in t.split()[1:]:
                if '=' in it:
                    k, v = it.split('=', 1)
                    try:
                        d[k] = int(v)
                    except ValueError:
                        pass
    return d


CASES = [
    ('pp-c4-d2-k8-sparse', 20000, 6000, 2, 8, 6.0, 'f32', False, False, 400),
    ('pp-c4-d2-k64-dense', 20480, 6000, 2, 64, 2.0, 'f32', False, False, 4),
]

ex_off = build(P, 'cells_off')
ex_on = os.path.join(HERE, '_out', '_v1980-cells-pipesplit_B.exe')
for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
    r1, e1 = ab.run(ex_on, c, os.path.join(OUTD, name + '.on.txt'), 40)
    r2, e2 = ab.run(ex_off, c, os.path.join(OUTD, name + '.off.txt'), 40)
    s1, s2 = st(e1), st(e2)
    same_out = (r1 == r2)
    print('%-22s  cells臂开: gmsk=%-7d vec=%-8d | 关: gmsk=%-7d vec=%-8d | 输出逐字节同=%s'
          % (name, s1.get('gmsk', 0), s1.get('vec', 0), s2.get('gmsk', 0), s2.get('vec', 0), same_out))
