# -*- coding: utf-8 -*-
"""v2154 覆盖探针：证明 29 用例到底有没有走进 `RadiusSmallDirect`（以及走的是哪一支）。

AGENTS §9 ⑳：动了 `RadiusSmallDirect` 就必须报「实际执行次数」，否则 29/29 全绿只等于「旧路自比旧路」。
本脚本在 **TU 副本**里插 4 个计数（不动交付包）：
  gA = 过了入口闸、真的进了 `RadiusSmallDirect`
  gB = 走 `segA` 支（bx>1 多批、三区序）      gC = 走 `!segA` 支
  gD = 走 `k % 8 != 0` 的写回尾路（刀 3 的掩码分支）
用法： python -B build\\v2154_cov.py
"""
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
OUTD = os.path.join(HERE, 'v2154_cov')
os.makedirs(OUTD, exist_ok=True)

src = io.open(os.path.join(HERE, '_suite_vec.py'), encoding='utf-8').read().replace('sys.exit(main())', 'pass')
ns = {'__name__': '_cases_only', '__file__': os.path.join(HERE, '_suite_vec.py')}
exec(compile(src, os.path.join(HERE, '_suite_vec.py'), 'exec'), ns)
CASES, ab = ns['CASES'], ns['ab']

PKG = 'v2154-us4-turbo'
with io.open(os.path.join(HERE, 'v2154_shim.h'), encoding='utf-8') as f:
    shim = f.read()
with io.open(ab.DRV, encoding='utf-8') as f:
    drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp'))

HITS = [
    ('const int64_t sLo = qs0 * kk;', '++gA;\n    const int64_t sLo = qs0 * kk;'),
    ('Duplicate(tmpi[t * asw], (int32_t)-1, kk8i);', '++gC; Duplicate(tmpi[t * asw], (int32_t)-1, kk8i);'),
    ('Duplicate(o1i[(uint32_t)((q0 + (int64_t)t) * kk8)], (int32_t)-1, kk8i);',
     '++gB; Duplicate(o1i[(uint32_t)((q0 + (int64_t)t) * kk8)], (int32_t)-1, kk8i);'),
    ('if ((kk & 7) != 0) {\n        Duplicate(mkpi, (int32_t)-1, 32u);',
     'if ((kk & 7) != 0) { ++gD;\n        Duplicate(mkpi, (int32_t)-1, 32u);'),
]
for old, new in HITS:
    assert core.count(old) == 1, '探针锚点命中 %d: %r' % (core.count(old), old[:60])
    core = core.replace(old, new)

parts = ['// 自动生成（build/v2154_cov.py）', ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
         'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
         'static long long gA = 0, gB = 0, gC = 0, gD = 0;',
         core, drv,
         'struct V2154Rep { ~V2154Rep() { fprintf(stderr, "COV %lld %lld %lld %lld\\n", gA, gB, gC, gD); } };',
         'static V2154Rep g_v2154_rep;']
tu = os.path.join(OUTD, '_tu_cov.cpp')
io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
exe = os.path.join(OUTD, '_cov.exe')
p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu], capture_output=True, text=True,
                   encoding='utf-8', errors='replace')
if p.returncode != 0:
    sys.stderr.write((p.stdout or '') + (p.stderr or ''))
    raise SystemExit('编译失败')

print('== v2154 覆盖探针（29 用例）==')
print('  %-22s %6s %6s %6s %6s' % ('case', 'gA', 'gB', 'gC', 'gD'))
tot = [0, 0, 0, 0]
for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
    r, e = ab.run(exe, c, os.path.join(OUTD, '%s.txt' % name), 1)
    line = [l for l in (e or '').split('\n') if l.startswith('COV ')]
    v = [int(x) for x in line[-1].split()[1:]] if line else [0, 0, 0, 0]
    tot = [a + b for a, b in zip(tot, v)]
    print('  %-22s %6d %6d %6d %6d' % (name, v[0], v[1], v[2], v[3]))
print('  %-22s %6d %6d %6d %6d' % ('TOTAL', tot[0], tot[1], tot[2], tot[3]))
print('')
print('判据：gA > 0 才说明 29/29 真的考到了 `RadiusSmallDirect`；gB > 0 才说明 `segA`（三区序）被考到。')
