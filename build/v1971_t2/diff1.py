# -*- coding: utf-8 -*-
"""定位 v1971-cells-t2 配对路径与父包输出的具体差异位置（复用 cnt.py 已编好的 exe，零编译）。

用法: python -X utf8 -B build/v1971_t2/diff1.py <case> [bn]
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
OUTD = os.path.join(HERE, '_pc')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_d.txt')

TABLE = {
    'k16':  ('c4-n16384-m6144-d2-k16', 16384, 6144, 2, 16, 6.0, 'f32', True, False, 400, 40),
    'k32':  ('c4-n16384-m6144-d2-k32', 16384, 6144, 2, 32, 6.0, 'f32', True, False, 400, 40),
    'm12k': ('c4-n20480-m12288-d2-k16', 20480, 12288, 2, 16, 6.0, 'f32', True, False, 400, 40),
    'ign':  ('ign-d2-n16384-m16384-k16', 16384, 16384, 2, 16, 6.0, 'f32', True, True, 400, 40),
}
key = [a for a in sys.argv[1:] if not a.isdigit()][0] if any(not a.isdigit() for a in sys.argv[1:]) else 'k16'
(name, n, m, d, k, r, dt, ign, same, half, bn) = TABLE[key]

seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
_nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)

res = {}
for tag in ('ON', 'PAR'):
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    o = os.path.join(OUTD, 'd.%s.%s.txt' % (name, tag))
    raw, err = ab.run(exe, c, o, bn)
    assert raw is not None, err[:300]
    res[tag] = raw

tON = res['ON'].split()
tPA = res['PAR'].split()
print('case=%s  bn=%d  tokens ON=%d PAR=%d  kk=%d' % (name, bn, len(tON), len(tPA), k))
assert len(tON) == len(tPA)
bad = [i for i in range(len(tON)) if tON[i] != tPA[i]]
print('差异 token 数 %d / %d  (%.3f%%)' % (len(bad), len(tON), 100.0 * len(bad) / len(tON)))
per = 2 * k
print('每查询 %d token ⇒ 差异落在 %d 条查询上' % (per, len({b // per for b in bad})))
# 查询位置（在整文件里的相对序号）与批内位置
qb = 512 // k
print('qb=%d  ⇒ 每批 %d token' % (qb, qb * per))
from collections import Counter
c_mod = Counter(b // per for b in bad)
print('差异查询序号（前 30）:', sorted(c_mod)[:30])
print('批内位置 mod qb:', sorted({(b // per) % qb for b in bad})[:40])
print('lane 内位置 mod kk:', sorted({((b // per) % qb) % k for b in bad})[:40])
print('o0/o1:', Counter('o0' if i % 2 == 0 else 'o1' for i in bad))
print('槽位 mod kk:', sorted({((b % per) // 2) % k for b in bad})[:40])
for i in bad[:10]:
    print('  tok %6d  q=%4d (批内 %3d) slot=%2d %s  ON=%-24s PAR=%s'
          % (i, i // per, (i // per) % qb, ((i % per) // 2) % k, 'o0' if i % 2 == 0 else 'o1',
             tON[i], tPA[i]))
q = bad[0] // per
print('')
print('== 出问题的查询 q=%d 的两行（slot 0..%d）==' % (q, k - 1))
print('  ON  o0:', [tON[q * per + 2 * s].decode() for s in range(k)])
print('  PAR o0:', [tPA[q * per + 2 * s].decode() for s in range(k)])
print('  ON  o1:', [tON[q * per + 2 * s + 1].decode() for s in range(k)])
print('  PAR o1:', [tPA[q * per + 2 * s + 1].decode() for s in range(k)])
q2 = bad[1] // per
print('== 第二个 q=%d ==' % q2)
print('  ON  o1:', [tON[q2 * per + 2 * s + 1].decode() for s in range(k)])
print('  PAR o1:', [tPA[q2 * per + 2 * s + 1].decode() for s in range(k)])
