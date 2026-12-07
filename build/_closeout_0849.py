# -*- coding: utf-8 -*-
"""台账追加 v735 第三次复测。"""
import io

LOG = 'build/shotlog.tsv'
sid = '6b04df1e85ad43bbe02aad1d'
txt = io.open(LOG, encoding='utf-8', errors='replace', newline='').read()
nl = '\r\n' if '\r\n' in txt else '\n'
assert sid not in txt
assert txt.endswith(nl)
row = ('2026-11-24 08:49:33', 'v735-qcells-ncby-n', sid,
       '9.063 / 7.147 / 70.352 / 632.712 / 310.882 / 425.787 / 9.430 / 8.147',
       '第三次同二进制复测，8/8 Pass，均分 32.32（窗口回落：c2 7.147、c8 8.147）。'
       'c5 310.882 为今晚最好；c4 632.712 与 08:19 一致 ⇒ 地板带稳定。'
       '三发同包读数 32.50 / 32.77 / 32.32 ⇒ **窗口带 ±0.45**，榜上取最高者 32.77',
       'v735复测(08:19, 32.77)')
txt += '\t'.join(row) + nl
io.open(LOG, 'w', encoding='utf-8', newline='').write(txt)
print('台账追加 v735 复测③')
