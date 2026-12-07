# -*- coding: utf-8 -*-
"""定位 `v1600-iplane` 与父包在网格臂 burst 档上的输出差异（哪一槽、谁写、写成什么）。"""
import importlib.util
import os
import struct
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
OUTD = os.path.join(ROOT, 'build', 'research', '2dtile', '_v1600_dbg')
os.makedirs(OUTD, exist_ok=True)

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())


def compose(pkg, tag):
    import subprocess
    with open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    parts = ['// dbg %s' % pkg, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core, drv]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败 %s' % pkg)
    return exe


name, n, m, d, k, r, dt, ign, same, half, bn = ('dbg', 4097, 600, 2, 32, 6.0, 'f32', False, False, 400, 40)
seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
_nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)

exP = compose('v940-c2vec', 'P')
exC = compose('v1600-iplane', 'C')
bP, _ = ab.run(exP, c, os.path.join(OUTD, 'P.txt'), bn)
bC, _ = ab.run(exC, c, os.path.join(OUTD, 'C.txt'), bn)
assert bP is not None and bC is not None
E = m * k
tok = bP.decode('utf-8').split()
print('输出 token %d 个 ⇒ E=%d（m=%d,k=%d）；父包首 token = %s' % (len(tok), E, m, k, tok[0]))
assert int(tok[0]) == E
vP = [int(x) for x in tok[1:1 + 2 * E]]
vC = [int(x) for x in bC.decode('utf-8').split()[1:1 + 2 * E]]
print('总槽 %d，差异 %d 个' % (len(vP), len(diff_ := [i for i in range(len(vP)) if vP[i] != vC[i]])))
print('  父包含哨兵 777 的槽数 = %d，本包 = %d' % (vP.count(777), vC.count(777)))
diff = diff_

cls = {}
for i in diff:
    row = 0 if i < E else 1
    s = i % E
    q = s // k
    pos = s % k
    key = (row, 'P=%d' % vP[i], 'C=%d' % vC[i])
    cls.setdefault(key, []).append((q, pos))
print('')
for key in sorted(cls, key=lambda t: -len(cls[t]))[:10]:
    lst = cls[key]
    print('  row%d %-8s %-8s × %-6d 例: %s' % (key[0], key[1], key[2], len(lst), lst[:6]))

# 逐查询命中数（父包 row0 上非 -1 的个数 = cntq）
print('')
print('前 6 条查询：父包 row0 的 i 段长度 / 本包同段长度')
for q in range(6):
    seg = [vP[q * k + t] for t in range(k)]
    segc = [vC[q * k + t] for t in range(k)]
    cp = sum(1 for t in range(k) if seg[t] != -1)
    cc = sum(1 for t in range(k) if segc[t] != -1)
    print('  q=%-4d P: %s  C: %s' % (q, seg[:12], segc[:12]))
