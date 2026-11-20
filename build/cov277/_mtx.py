# -*- coding: utf-8 -*-
"""统计 178 条矩阵上 shipped kernel（v218 语义）与题面忠实 ref 的差分。"""
import collections
import io
import re

P = (r"C:\Users\Lenovo\AppData\Local\Temp\dsh-spill-8HmhDI"
     r"\session-c695d5dbcc01\3873505dfd5d-job_output.txt")

t = io.open(P, encoding='utf-8', errors='replace').read()

pat = re.compile(r'FAIL\[\S*case(\d+)\.txt\] bn=(\d+) row=(\d) slot=(\d+) '
                 r'\(query (\d+), kth (\d+)\): got (-?\d+) want (-?\d+) \| (.*)')
fails = pat.findall(t)
print('FAIL 行数            :', len(fails))

allcases = sorted({c for c in re.findall(r'case(\d+)\.txt', t)})
fcases = sorted({f[0] for f in fails})
print('本次跑的用例数       :', len(allcases))
print('有不符的用例数       :', len(fcases), '({:.1f}%)'.format(100.0 * len(fcases) / max(1, len(allcases))))

bn1 = [f for f in fails if f[1] == '1']
print('bn=1 的不符用例数    :', len({f[0] for f in bn1}),
      '⇒ bn 无关:', len({f[0] for f in bn1}) == len(fcases))

print('got/want 分布 (top6) :', collections.Counter((f[6], f[7]) for f in fails).most_common(6))

print('每有问题用例的元信息（前 14 条）:')
meta = {}
for f in fails:
    c = f[0]
    if c not in meta:
        meta[c] = f[8]
for c in fcases[:14]:
    print('   case%s  %s' % (c, meta[c]))

# 首个不符槽位与查询号的关系：got == query ⇒ 我们溢出填充
ovf = sum(1 for f in fails if f[6] == f[4])
print('got == query 的行    : %d / %d  ⇒ 我方"多填"（ref 要 -1）' % (ovf, len(fails)))

tail = [l for l in t.split('\n') if l.strip()][-4:]
print('TAIL:')
for l in tail:
    print('   ', l)
