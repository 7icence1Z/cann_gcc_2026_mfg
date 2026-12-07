# -*- coding: utf-8 -*-
"""把 v881-nb4k 这一发写进台账（唯一写入口）。"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
P = ROOT / 'build' / 'shotlog.tsv'

ROW = ('2026-11-25 11:56\tv881-nb4k\t6b065c7485ad43bbe0a59719\t'
       '9.550 / 7.267 / 71.984 / 602.462 / 265.202 / 828.803 / 9.857 / 7.897\t'
       '[grid 臂 NB 加 ms 档 4096] 恢复 v663 的时代机制：NB = (qs1-qs0)*a.k > 1000 ? 4096 : 原式（4096 档最外层）。'
       '**混合结果，但两条都是新事实**：'
       '① **c3 75.121 -> 71.984（-4.2%，真赢）** ⇒ grid 臂的块宽是真旋钮；'
       '② **c6 382.410 -> 828.803（+117%，崩）** ⇒ 崩因正是预警的 `wEnd` 越 188 KB ⇒ `wOK=false` ⇒ '
       '**攒批写回被静默关掉**，c6 退回逐槽标量存（不是变慢，是回退到低效路径）。'
       'c5 260.158 -> 265.202（+1.9%）**确认 c5 在 cells 臂、NB 打不到它** ⇒ v659/v663 那 -10~12% 只适用于'
       '当年 c5 还在 grid 臂的时代。c1/c2/c7/c8 +1~4%（噪声/字节税）。'
       '⇒ 真正的目标变成「**让大 NB 与攒批写回同时装进 UB**」：给 wOK 腾空间，c3 与 c6（都在 grid 臂）可能一起吃下。'
       '净字节 -2516，md5 969568764DD747D7EE375E2D25C842ED。衍生均分 32.14 < 榜上 32.89。')

t = P.read_text(encoding='utf-8')
if not t.endswith('\n'):
    t += '\n'
body = [l for l in t.split('\n') if l.strip() != '']
assert not any('v881-nb4k' in l for l in body), '已记过'
out = '\n'.join(body) + '\n' + ROW + '\n'
assert '\r' not in out
P.write_text(out, encoding='utf-8', newline='\n')
print('appended; today rows =',
      len([l for l in P.read_text(encoding='utf-8').split('\n')
           if l.startswith('2026-11-25')]))
