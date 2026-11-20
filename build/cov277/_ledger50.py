# -*- coding: utf-8 -*-
"""第 50 炮读数落地：台账三要素一次写齐。

用法： python build/cov277/_ledger50.py --sid XXX --p2 0.35 --t1 38.1 --t2 10.2
"""
import argparse
import io
import time

ap = argparse.ArgumentParser()
ap.add_argument('--sid', required=True)
ap.add_argument('--p2', type=float, required=True)
ap.add_argument('--t1', type=float, required=True)
ap.add_argument('--t2', type=float, required=True)
ap.add_argument('--ts', default='')
A = ap.parse_args()
TS = A.ts or time.strftime('%Y-%m-%d %H:%M:%S')


def rw(path, fn, limit=None):
    t = io.open(path, encoding='utf-8', newline='').read()
    out = fn(t)
    assert out != t, path
    ctrl = [c for c in out if ord(c) < 0x20 and c not in '\n\t']
    assert not ctrl and '\r' not in out, path
    n = len(out.encode('utf-8'))
    if limit is not None:
        assert n <= limit, (path, n, limit)
    io.open(path, 'w', encoding='utf-8', newline='').write(out)
    print('OK %-42s %7d B' % (path, n))


def f1(t):
    assert 'v277-row0minus' not in t
    return t + '%s\tv277-row0minus\t%s\tPass prec=1 %.3fus\tWA prec=%g %.3fus\tWrong Answer\n' % (
        TS, A.sid, A.t1, A.p2, A.t2)


rw('build/shotlog.tsv', f1)

READ = """
#### 第 50 炮读数（%s，sid `%s`）

| 项 | 读数 |
|---|---|
| 用例 1 | `Pass` `%.3f µs` |
| 用例 2 | `WA` `prec = %g`（`%.3f µs`） |
""" % (TS, A.sid, A.t1, A.p2, A.t2)


def f2(t):
    return t.rstrip('\n') + '\n' + READ


rw('build/overnight/FIRE_1118.md', f2)


def f3(t):
    old = '| 用例 1 | 待填 |\n| 用例 2 | 待填 |\n| 用例 3–8 | 待填 |'
    new = ('| 用例 1 | `Pass` `%.3f µs` |\n| 用例 2 | `WA` `prec = %g`（sid `%s`） |\n'
           '| 用例 3–8 | `Skipped`（用例 2 首败后的显示标记，非未执行） |' % (A.t1, A.p2, A.sid))
    assert t.count(old) == 1
    return t.replace(old, new)


rw('ops/radius/v277-row0minus/NOTES.md', f3)
print('ALL OK — 接着写解读（FIRE §4.57 尾部 / cov277 REPORT §N / AGENTS 顶部），再跑 shots_verify')
