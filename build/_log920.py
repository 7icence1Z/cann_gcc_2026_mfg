# -*- coding: utf-8 -*-
"""把 v920-c6 写进台账（唯一写入口）。"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
P = ROOT / 'build' / 'shotlog.tsv'

ROW = ('2026-11-25 12:31\tv920-c6\t6b06648b85ad43bbe0b7f39d\t'
       '8.927 / 7.310 / 70.585 / 599.468 / 265.922 / 1182.363 / 9.313 / 7.673\t'
       '[负结果·方向判死] c6 档块宽 512 -> 64*ceil(k/8)（意图：让一块盖住一条查询，砍 lane 浪费）。'
       '**c6 382.410 -> 1182.363（+209%），命中预登记最坏支「>420 ⇒ 密度假设错」。**'
       '与 v881 的 c6 +117% 同向：**两次给 c6 加块就崩，v870 的 382.410 出在 NB=512**'
       '⇒ **c6 的账是块头开销，不是 lane 浪费；NB 要随 1/p 反向放大，不要缩小。**'
       '连带否掉 open-d「c6 n<=512 ⇒ 主要是宽度浪费」的推论（n<=512 可能对，但缩小 NB 恰是反方向）。'
       'c3 70.585（-6.0%，与 v886 的 70.146 同level，属该形状噪声/字节，非本包机制）；'
       'c4 -0.1%、c5 +2.2%、c1 -0.8%、c2 -1.6%、c7 -1.5%、c8 -0.1% 全在噪声内。'
       '净字节 -1991，md5 821A45C7EAF87BECAB5B8BA5FA74E005。'
       '**派生结论：c6 的下一发必须是 v900-nbw（NB=4096 + 回收 oIX 死槽拉回 wOK=1），不是更小的 NB。**')

t = P.read_text(encoding='utf-8')
if not t.endswith('\n'):
    t += '\n'
body = [l for l in t.split('\n') if l.strip() != '']
assert not any('v920-c6' in l for l in body), '已记过'
out = '\n'.join(body) + '\n' + ROW + '\n'
assert '\r' not in out
P.write_text(out, encoding='utf-8', newline='\n')
print('appended; today rows =',
      len([l for l in P.read_text(encoding='utf-8').split('\n')
           if l.startswith('2026-11-25')]))
