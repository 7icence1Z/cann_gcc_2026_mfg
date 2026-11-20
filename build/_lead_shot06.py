# -*- coding: utf-8 -*-
"""第 6 炮（v219-wraplocal）记账 + 用例 2 读数重复结构分析。

分析目标：项目从 11-17 起一直假设"用例 2 每次提交重随机 shape"。若该假设为真，
48 炮里两个语义不同的包读出**逐位相同**的 precision 应当是极小概率事件；
若重复频繁，则说明 case-2 数据大概率是**固定的**（或来自很小的样本池），
那么跨炮比较是合法的，而"0.325 vs 0.7125 不可能共存"就变成一条需要解释的硬矛盾。
"""
import io
import re
from collections import Counter

SHOTLOG = 'build/shotlog.tsv'

# ---------------------------------------------------------------------------
# 1) 台账：这就是三要素里的第 1 项（包 NOTES §5 与 FIRE §4.13 马上补）
# ---------------------------------------------------------------------------
rows = [l.split('\t') for l in open(SHOTLOG, encoding='utf-8',
                                    newline='').read().split('\n') if l.strip()]
hdr = rows[0]
print('shotlog 表头 =', hdr)
data = rows[1:]
print('当前炮数 =', len(data))
assert 'v219-wraplocal' in open(SHOTLOG, encoding='utf-8', newline='').read(), \
    '请先跑 python tools/shots.py sync'

# ---------------------------------------------------------------------------
# 2) 用例 2 读数重复结构
# ---------------------------------------------------------------------------
prec_by_var = {}
for r in data:
    var = r[1]
    c2 = r[3]
    m = re.search(r'prec=([0-9.]+)', c2)
    if m:
        v = float(m.group(1))
        prec_by_var.setdefault(var, []).append(v)

print('\n有 case2 读数的包数 =', len(prec_by_var))
# 精确重复组（按数值分组）
by_val = {}
for var, vs in prec_by_var.items():
    for v in vs:
        by_val.setdefault(round(v, 12), []).append(var)

vals = sorted(by_val)
print('不同读数个数 =', len(vals), '/ 读数总数 =', sum(len(v) for v in by_val.values()))
print('\n重复出现的读数（>=2 次）:')
dups = [(v, by_val[v]) for v in vals if len(by_val[v]) >= 2]
for v, vs in dups:
    print('  %-20r  x%d   %s' % (v, len(vs), vs))
print('\n重复读数个数 =', len(dups), ' 覆盖炮数 =', sum(len(v) for v in by_val[v] for v in [v]) if dups else 0)

# 网格检验：所有读数 *160 是否整数
bad_grid = [(v, v * 160) for v in vals if abs(round(v * 160) - v * 160) > 1e-9]
print('\n不在 1/160 网格上的读数 =', bad_grid[:10], len(bad_grid))

# 每个读数对应的 k/160
print('\n读数 -> k/160:')
for v in vals:
    print('  %-20r = %d/160' % (v, round(v * 160)))

# ---------------------------------------------------------------------------
# 3) 重复读数与语义的关系（同义语义的重复是可解释的；异义语义重复则否）
# ---------------------------------------------------------------------------
if dups:
    print('\n需要人工解释的重复组（同值不同包）:')
    for v, vs in dups:
        print('  %r : %s' % (v, vs))
