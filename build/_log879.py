# -*- coding: utf-8 -*-
"""把 v879-vecpartial 这一发写进台账（唯一写入口）。"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
P = ROOT / 'build' / 'shotlog.tsv'

ROW = ('2026-11-25 11:43\tv879-vecpartial\t6b06597585ad43bbe09e5196\t'
       '9.250 / 7.273 / 71.443 / 615.551 / 342.163 / 382.945 / 9.413 / 7.910\t'
       '[capacity=2048 缺口测量] 部分命中（0<nh<k）也走向量 DataCopyPad 落盘，'
       '替掉逐命中标量存。**判题负结果但给了干净死因**：c5 367.694 -> 342.163（仅 -6.9%），'
       '离 v870 的 260.158 还差 32% ⇒ **标量部分写只值 6.9 个点，剩下 32% 是 packet 减半让精确复核调用次数翻倍**；'
       'c4 615.551（噪声内）、c6 382.945（不动）。衍生均分 32.09 < 榜上 32.89。'
       '⇒ **capacity=2048 族正式关闭**，连带 v876-cap2kpair 不必发（缺的 32% 靠双链交叠补不回来）。'
       '同时确认 DataCopyPad 的 blockLen=nh*8（非 32 B 倍数，如 24 B）在真机**不炸**（8/8 Pass）——'
       '这是本发附带拿到的 API 事实，解开 v871/v875 悬着的那条风险。')

t = P.read_text(encoding='utf-8')
if not t.endswith('\n'):
    t += '\n'
body = [l for l in t.split('\n') if l.strip() != '']
assert not any('v879-vecpartial' in l for l in body), '已记过'
out = '\n'.join(body) + '\n' + ROW + '\n'
assert '\r' not in out
P.write_text(out, encoding='utf-8', newline='\n')
print('appended; today rows =',
      len([l for l in P.read_text(encoding='utf-8').split('\n')
           if l.startswith('2026-11-25')]))
