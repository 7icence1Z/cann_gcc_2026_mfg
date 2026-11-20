# -*- coding: utf-8 -*-
"""复核用户给的 A-min 输入在 radius_ref.MATRIX 各格里是否给出 4 个两两不同的输出。
只读：不改任何包/台账。"""
import io
import sys
import numpy as np

sys.path.insert(0, 'tools')
import radius_ref as R


def mk():
    x = np.array([[0.0, 0.0], [50.0, 0.0], [1.0, 0.0]], dtype=np.float32)
    y = np.array([[500.0, 0.0], [0.0, 0.0]], dtype=np.float32)
    return R.CASE(x=x, y=y, r=2.0, k=2,
                  ptr_x=[0, 1, 2, 3], ptr_y=[0, 1, 2],
                  ignore_same=False, dtype='f32')


case = mk()
cells = [c for c in R.MATRIX if isinstance(c, dict)]
print('MATRIX 格数 =', len(cells))
names = [c['name'] for c in cells]

# 1) 列出四窗口各自的格名组合（按除 window 外的轴名分组）
keys = ('excl', 'jframe', 'order', 'trunc', 'band', 'batch', 'start', 'slot', 'dtype')
groups = {}
for c in cells:
    w = c.get('window')
    if w not in R.WINDOWS_ALL:
        continue
    k = tuple(c.get(x) for x in keys)
    groups.setdefault(k, {})[w] = c['name']

print('\n-- 除 window 外其余轴完全相同、且四窗口都齐的组合 --')
full4 = 0
for k, d in sorted(groups.items(), key=lambda kv: str(kv[0])):
    if len(d) == len(R.WINDOWS_ALL):
        full4 += 1
        sig = {}
        for w in R.WINDOWS_ALL:
            g = R.golden(case, d[w])
            sig[w] = (tuple(np.asarray(g[0]).ravel().tolist()),
                      tuple(np.asarray(g[1]).ravel().tolist()))
        uniq = len(set(sig.values()))
        print('  axes=%s' % (k,))
        for w in R.WINDOWS_ALL:
            print('    %-28s row0=%s row1=%s' % (d[w], list(sig[w][0]), list(sig[w][1])))
        print('    => 不同输出数 = %d / 4' % uniq)
if full4 == 0:
    print('  （没有：wrap 只在与其它窗口不同轴时存在）')

print('\n-- 用户列出的四个格 --')
for nm in ('closed-none-global-scan', 'suffix-none-global-scan',
           'full-none-global-scan', 'wrap-attrlocal-global-scan'):
    if nm not in R.MATRIX_NAMES:
        print('  %-30s 不存在于 MATRIX' % nm)
        continue
    g = R.golden(case, nm)
    print('  %-30s row0=%s row1=%s' % (nm, np.asarray(g[0]).ravel().tolist(),
                                       np.asarray(g[1]).ravel().tolist()))

print('\n-- 用户指出的两对“无差”断言 --')
for a, b in (('closed-none-global-scan', 'closed-attrlocal-global-scan'),
             ('suffix-none-global-scan', 'suffix-attrlocal-global-scan')):
    if a in R.MATRIX_NAMES and b in R.MATRIX_NAMES:
        ga, gb = R.golden(case, a), R.golden(case, b)
        same = np.array_equal(np.asarray(ga), np.asarray(gb))
        print('  %-32s vs %-32s 逐元素相同=%s' % (a, b, same))
    else:
        print('  缺格：%s / %s' % (a, b))

print('\n-- 各窗口是否存在 excl=none / jframe=global 的格 --')
for w in R.WINDOWS_ALL:
    have = [c['name'] for c in cells if c.get('window') == w
            and c.get('excl') == 'none' and c.get('jframe') == 'global']
    print('  %-7s excl=none&jframe=global 的格: %s' % (w, have if have else '无'))
