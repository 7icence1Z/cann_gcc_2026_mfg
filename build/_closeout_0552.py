# -*- coding: utf-8 -*-
import io

LOG = 'build/shotlog.tsv'
sid = '6b04b4ef85ad43bbe0ea5420'
txt = io.open(LOG, encoding='utf-8', errors='replace', newline='').read()
nl = '\r\n' if '\r\n' in txt else '\n'
assert sid not in txt, 'sid 已在台账'
if not txt.endswith(nl):
    txt += nl
row = ('2026-11-24 05:49:34', 'v732-qcells-nc80', sid,
       '8.910 / 6.910 / 71.038 / 757.915 / 367.914 / 423.495 / 9.370 / 7.520',
       '**8/8 Pass**；唯一变量 = 格数 64→80 且格→核映射换成均匀切分（并行度 = 格数，40 核 ⇒ 80=40×2 才配平）。'
       'c4 834.957→757.915(−9.2%)、c5 391.333→367.914(−6.0%)；c2=6.910（好窗口）⇒ **均分 33.01 新纪录**',
       '上个纪录 v728 32.73')
txt += '\t'.join(row) + nl
io.open(LOG, 'w', encoding='utf-8', newline='').write(txt)
print('台账追加 v732')
