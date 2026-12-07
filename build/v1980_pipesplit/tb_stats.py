# -*- coding: utf-8 -*-
"""v1980 专项 · 插桩版：每核 `ok` 计数 + `Σnq == m` + `al/Tb` 直方图。

`AGENTS.md` §9 ⑳ 要求「依赖每核工作量/分区平衡的新分支必须报**每核 `ok=0/1` 计数 + `Σnq == m`**」。
架构 D 的 `Tb`（批宽）正是**由每核工作量 `used` 决定**的旋钮 ⇒ 必须给出这个表。

做法：把本包 kernel 复制到 `_tb/_tb_kernel.cpp`，**只加一行 `fprintf`**（在 `Tb` 算完之后），
打印 `q0 q1 al tb nq`；宿主模拟器对每个 `bid` 顺序调用一次核函数，`a.q0/a.q1` 就是该核的查询区间
⇒ 按 `(q0,q1)` 分组即可还原**每核**的 `Σnq`，与 `q1-q0` 比对得 `ok`。
⚠️ 插桩副本只在 `build/` 里，**不进包**；包本身零 `PRINTF`。
"""
import importlib.util
import io
import os
import re
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
OUTD = os.path.join(HERE, '_tb')
os.makedirs(OUTD, exist_ok=True)

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_c_%d.txt' % os.getpid())
BN = 40

KERN = os.path.join(ROOT, 'ops', 'radius', 'v1980-cells-pipesplit', 'op_kernel', 'radius.cpp')
with io.open(KERN, encoding='utf-8', newline='') as f:
    txt = f.read()

ANCHOR = '    const int wordsPerQ = al >> 6;'
assert txt.count(ANCHOR) == 1
txt = txt.replace(ANCHOR,
                  '    fprintf(stderr, "TB %lld %lld %d %d %d %d\\n", (long long)a.q0, (long long)a.q1,\n'
                  '            al, Tb, nq, used);\n' + ANCHOR)
P = os.path.join(OUTD, '_tb_kernel.cpp')
with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(txt)

with io.open(ab.SHIM, encoding='utf-8') as f:
    shim = f.read()
with io.open(ab.DRV, encoding='utf-8') as f:
    drv = f.read()
drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
parts = ['// tb-instrumented', ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
         'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', ab.SIM.extract_core(P), drv]
tu = os.path.join(OUTD, '_tu.cpp')
with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
    f.write('\n'.join(parts))
exe = os.path.join(OUTD, '_tb.exe')
p = ab.subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                      capture_output=True, text=True, encoding='utf-8', errors='replace')
if p.returncode != 0:
    sys.stderr.write((p.stdout or '') + (p.stderr or ''))
    raise SystemExit('compile failed')
print('  编译 OK: _tb.exe')

CASES = [
    ('pp-c4-d2-k64-h37',   20480,  6000, 2, 64,  6.0, 'f32', False, False, 250, False),
    ('pp-c4-d2-k64-tb3',   20480,  6000, 2, 64,  6.0, 'f32', False, False, 400, False),
    ('pp-c4-d2-k64-tb8',   20480,  6000, 2, 64,  6.0, 'f32', False, False, 600, False),
    ('pp-c4-d2-k32-tail',  16384,  6144, 2, 32,  6.0, 'f32', False, False, 400, True),
    ('pp-c4-d2-k16-nohit', 16384,  6144, 2, 16,  0.5, 'f32', False, False, 400, False),
    ('pp-c5-d3-k64-f16',   61440,  5100, 3, 64,  6.0, 'f16', False, False, 400, False),
    ('pp-c5-d3-k64-tb1',   61440,  5100, 3, 64,  6.0, 'f32', False, False, 140, False),
    ('pp-ign-d2-k16',      20000, 20000, 2, 16,  6.0, 'f32', True,  True,  400, False),
]

RE = re.compile(r'^TB (-?\d+) (-?\d+) (\d+) (\d+) (\d+) (\d+)$')
print('')
print('%-22s %6s %6s %5s %-14s %-12s %-9s %s'
      % ('case', 'Σnq', 'm', '核数', 'used[min,max]', 'al[min,max]', 'Tb 直方图', '判定'))
print('-' * 108)
allok = True
for (name, n, m, d, k, r, dt, ign, same, half, th) in CASES:
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                        same=same, half=half, tailhit=th)
    rr, ee = ab.run(exe, c, os.path.join(OUTD, name + '.txt'), BN)
    if rr is None:
        print('  %-22s 运行失败 %s' % (name, (ee or '')[:80]))
        allok = False
        continue
    rows = []
    for ln in (ee or '').split('\n'):
        mt = RE.match(ln.strip())
        if mt:
            rows.append(tuple(int(x) for x in mt.groups()))
    if not rows:
        print('  %-22s 未进快路（0 次调用）' % name)
        allok = False
        continue
    per, calls, tbhist = {}, {}, {}
    umin, umax, almin, almax = 10 ** 9, 0, 10 ** 9, 0
    for (q0, q1, al, tb, nq, used) in rows:
        per[q0] = per.get(q0, 0) + nq
        calls[q0] = calls.get(q0, 0) + 1
        tbhist[tb] = tbhist.get(tb, 0) + 1
        umin, umax = min(umin, used), max(umax, used)
        almin, almax = min(almin, al), max(almax, al)
    snq = sum(per.values())
    ncore = len(per)
    tbh = ' '.join('%d:%d' % (t, tbhist[t]) for t in sorted(tbhist))
    ok = (snq == m) and (ncore == BN) and min(per.values()) > 0
    if not ok:
        allok = False
    print('  %-22s %6d %6d %5d %-14s %-12s %-9s %s'
          % (name, snq, m, ncore, '%d,%d' % (umin, umax), '%d,%d' % (almin, almax), tbh,
             'ok' if ok else 'FAIL Σnq≠m/空核'))
    print('  %-22s   每核 Σnq: min=%d max=%d  每核 cell 次数: min=%d max=%d'
          % ('', min(per.values()), max(per.values()),
             min(calls.values()), max(calls.values())))
print('')
print('RESULT: %s' % ('PASS（每核 ok 全 1 且 Σnq==m）' if allok else 'FAIL'))
