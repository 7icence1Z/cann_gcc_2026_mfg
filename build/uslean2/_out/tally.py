# -*- coding: utf-8 -*-
"""从 full20.log 汇总覆盖矩阵（只读日志，不改任何包）。"""
import io

rows = []
_raw = io.open('build/uslean2/_out/full20.log', 'rb').read()
_enc = 'utf-16' if _raw[:2] in (b'\xff\xfe', b'\xfe\xff') else 'utf-8'
for line in io.open('build/uslean2/_out/full20.log', encoding=_enc, errors='replace'):
    t = line.split()
    if len(t) < 20 or t[9] != '|':
        continue
    try:
        rows.append(dict(name=t[0], n=int(t[1]), m=int(t[2]), d=int(t[3]), k=int(t[4]),
                         r=t[5], ign=t[6], seg=t[7], f16=t[8],
                         gA=t[10], gB0=t[11], gB1=t[12], AB1=t[13],
                         vec=t[15], sl=int(t[16]), take=t[17], verdict=t[19]))
    except (ValueError, IndexError):
        continue

print('rows', len(rows))
print()
print('按 n 汇总（接管 = slok/20 的全核数）：')
for n in (64, 128, 200, 512, 1024, 2048):
    same = [r for r in rows if r['n'] == n]
    full = [r for r in same if r['take'] == '20/20']
    zero = [r for r in same if r['take'] == '0/20']
    print('  n=%-5d 用例 %3d   全核接管 %3d   零接管 %3d' % (n, len(same), len(full), len(zero)))
print()
print('零接管的用例（分类）：')
from collections import Counter
c = Counter(r['name'].split('-')[0] + ('|f16' if r['f16'] == 'Y' else '') for r in rows if r['take'] == '0/20')
print('  ', dict(c))
print()
print('各档类 × 形状数的接管情况：')
for tag in ('dense', 'zero', 'r0', 'exact', 'ign-on', 'ign-off', 'f16-dense', 'f16-zero', 'emptyb'):
    sub = [r for r in rows if r['name'].startswith(tag)]
    if not sub:
        continue
    full = sum(1 for r in sub if r['take'] == '20/20')
    print('  %-10s 用例 %3d  全核接管 %3d  verdict=%s'
          % (tag, len(sub), full, sorted({r['verdict'] for r in sub})))
print()
print('不一致（g==A / g==B0 / g==B1 / A==B1 任一非 OK）的行：')
for r in rows:
    if r['verdict'] == 'PASS' and 'DIFF' in (r['gA'], r['gB0'], r['gB1'], r['AB1']):
        print('  ', r['name'], r['gA'], r['gB0'], r['gB1'], r['AB1'])
print('  （无输出 = 全部逐元素全等）')
