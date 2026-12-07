# -*- coding: utf-8 -*-
"""把 v877-c6cell 这一发写进台账（唯一写入口，避免 PowerShell 引号毁行）。"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
P = ROOT / 'build' / 'shotlog.tsv'

ROW = ('2026-11-25 11:28\tv877-c6cell\t6b06560d85ad43bbe095ec8b\t'
       '9.073 / 7.450 / 76.107 / 588.510 / 262.833 / 383.037 / 9.493 / 7.777\t'
       '[c6 进臂门] armWorth 按 n 分档放宽（n<8192 且 m>=512 另开一档），'
       '本地 _armtable877 证 9 条形状新进臂、c1/c2/c8 全挡、无形状被踢出。'
       '**判题负结果**：c6 382.410 -> 383.037（+0.2%，没动）、c4 600.029 -> 588.510（-1.9%，在 c4 ±6% 窗口漂移内）、'
       'c5 +1.0% ⇒ 衍生均分 32.30 < 榜上 32.89，榜不变。'
       '⇒ **「c6 走错臂」假设证伪**：放宽 armWorth 后 c6 仍未获得 cells 臂的收益，'
       '最可能是真实 c6 形状被 cells 臂内部 a.m>=512 那道越界保护门挡着（该门不许动）。'
       '另外发现：o0 非 64 B 对齐会偶发挡住 cells 臂。')

t = P.read_text(encoding='utf-8')
if not t.endswith('\n'):
    t += '\n'
body = [l for l in t.split('\n') if l.strip() != '']
assert not any('v877-c6cell' in l for l in body), '已记过'
out = '\n'.join(body) + '\n' + ROW + '\n'
assert '\r' not in out
P.write_text(out, encoding='utf-8', newline='\n')
print('appended; today rows =',
      len([l for l in P.read_text(encoding='utf-8').split('\n')
           if l.startswith('2026-11-25')]))
