# -*- coding: utf-8 -*-
"""台账追加 v735（v735-qcells-ncby-n）。"""
import io

LOG = 'build/shotlog.tsv'
sid = '6b04ca0585ad43bbe0092f15'
txt = io.open(LOG, encoding='utf-8', errors='replace', newline='').read()
nl = '\r\n' if '\r\n' in txt else '\n'
assert sid not in txt
assert txt.endswith(nl)
row = ('2026-11-24 07:19:33', 'v735-qcells-ncby-n', sid,
       '9.177 / 7.137 / 68.623 / 621.044 / 313.892 / 425.794 / 9.470 / 7.917',
       '**8/8 Pass**；唯一变量 = 格数按 n 自适应（`n>32768 ? 40 : 80`，两条支各由 v733/v734 实证）。'
       '判据 1 双命中：**c4 621.044**（v733 655.416 / v734 714.664）＋**c5 313.892**（v734 317.146）'
       '⇒ 两端组合成立、格数轴定稿。c2=7.137（中好窗口）⇒ 均分 32.50（今晚最高）',
       'v734(06:49, nc40, c2 7.170, 32.14)')
txt += '\t'.join(row) + nl
io.open(LOG, 'w', encoding='utf-8', newline='').write(txt)
print('台账追加 v735')
