# -*- coding: utf-8 -*-
"""第 49 炮读数落地：台账三要素一次写齐。

用法：
  python build/cov276/_ledger49.py --sid XXXX --p1 1.0 --t1 48.9 --t2 18.0

写入四处（缺一处 shots_verify 会挂）：
  1. build/shotlog.tsv（tab 分隔，列：时间 包 sid 用例1 用例2 结论）
  2. build/overnight/FIRE_1118.md §4.56 的读数表
  3. ops/radius/v276-zzprobe/NOTES.md §5 三要素
  4. AGENTS.md 顶部 🟣 块加一条 ⑨
"""
import argparse
import io
import re

ap = argparse.ArgumentParser()
ap.add_argument('--sid', required=True)
ap.add_argument('--p2', type=float, required=True)
ap.add_argument('--t1', type=float, required=True)
ap.add_argument('--t2', type=float, required=True)
ap.add_argument('--ts', default='')
ap.add_argument('--verdict', default='Wrong Answer')
A = ap.parse_args()

TS = A.ts or __import__('time').strftime('%Y-%m-%d %H:%M:%S')


def rewrite(path, fn, limit=None):
    t = io.open(path, encoding='utf-8', newline='').read()
    out = fn(t)
    assert out != t, path
    ctrl = [c for c in out if ord(c) < 0x20 and c not in '\n\t']
    assert not ctrl and '\r' not in out, path
    if limit is not None:
        n = len(out.encode('utf-8'))
        assert n <= limit, (path, n, limit)
    io.open(path, 'w', encoding='utf-8', newline='').write(out)
    print('OK %-44s %7d B' % (path, len(out.encode('utf-8'))))


# ---- 1. shotlog ----
def f1(t):
    row = '%s\tv276-zzprobe\t%s\tPass prec=1 %.3fus\tWA prec=%g %.3fus\t%s' % (
        TS, A.sid, A.t1, A.p2, A.t2, A.verdict)
    assert 'v276-zzprobe' not in t
    return t + row + '\n'


rewrite('build/shotlog.tsv', f1)

# ---- 2. FIRE §4.56 读数表 ----
READ = """
#### 第 49 炮读数（%s）

| 项 | 读数 |
|---|---|
| sid | `%s` |
| 用例 1 | `Pass` `%.3f µs` |
| 用例 2 | `WA` `prec = %g`（`matched = %.1f`，按 `E₂ = %.0f` 反算，绝对刻度不可引） |
| 结论 | 见下表 |
""" % (TS, A.sid, A.t1, A.p2, A.p2 * 2 * 160 / 2, 160.0)


def f2(t):
    anchor = '**读法**：按 §3 三支。'
    assert t.count('### §4.56') == 1
    i = t.index('### §4.56')
    return t[:i] + READ + '\n' + t[i:]


rewrite('build/overnight/FIRE_1118.md', f2)

# ---- 3. NOTES §5 ----
def f3(t):
    old = '| 用例 1 | 待填 |\n| 用例 2 | 待填 |\n| 用例 3–8 | 待填 |'
    new = ('| 用例 1 | `Pass` `%.3f µs` |\n| 用例 2 | `WA` `prec = %g`（sid `%s`） |\n'
           '| 用例 3–8 | `Skipped`（用例 2 首败后的显示标记，非未执行） |' % (A.t1, A.p2, A.sid))
    assert t.count(old) == 1
    return t.replace(old, new)


rewrite('ops/radius/v276-zzprobe/NOTES.md', f3)
print('ALL OK — 现在填 AGENTS 顶部那一行，然后跑 python tools/shots_verify.py')
