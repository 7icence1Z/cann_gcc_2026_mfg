# -*- coding: utf-8 -*-
import io

LOG = 'build/shotlog.tsv'
sid = '6b049fd785ad43bbe0c9ffd2'
txt = io.open(LOG, encoding='utf-8', errors='replace', newline='').read()
nl = '\r\n' if '\r\n' in txt else '\n'
assert sid not in txt, 'sid 已在台账'
if not txt.endswith(nl):
    txt += nl
row = ('2026-11-24 04:19:35', 'v728-qcells-nc64', sid,
       '8.803 / 6.997 / 70.865 / 917.673 / 394.232 / 428.290 / 9.193 / 7.680',
       '**8/8 Pass**；唯一变量 = 查询侧空间格数 128→64（判据常数仍 128，路由不变）。'
       'c4 1044.877→917.673(−12.2%)、c5 529.030→394.232(−25.5%)；c3 70.865、c6 428.290 未进臂。'
       '均分 **32.73**（本晚最好，超 v648 的 32.55）。判据 1 命中 ⇒ 下一发 nc=32',
       '同窗对照 v727(03:49)、v726(03:19)')
txt += '\t'.join(row) + nl
io.open(LOG, 'w', encoding='utf-8', newline='').write(txt)
print('台账追加 v728')
