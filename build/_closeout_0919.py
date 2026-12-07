# -*- coding: utf-8 -*-
"""台账追加 v735 第四次复测。"""
import io

LOG = 'build/shotlog.tsv'
sid = '6b04e62585ad43bbe037f4af'
txt = io.open(LOG, encoding='utf-8', errors='replace', newline='').read()
nl = '\r\n' if '\r\n' in txt else '\n'
assert sid not in txt
assert txt.endswith(nl)
row = ('2026-11-24 09:19:33', 'v735-qcells-ncby-n', sid,
       '9.153 / 7.173 / 70.095 / 636.308 / 312.712 / 425.430 / 9.530 / 7.940',
       '第四次同二进制复测，8/8 Pass，均分 32.33。四发读数 32.50 / **32.77** / 32.32 / 32.33 '
       '⇒ 中位数 32.4、窗口带 ±0.45 ⇒ **赌窗口已到边际**（4 发未超首日最好值 32.77），停止抽签',
       'v735复测③(08:49, 32.32)')
txt += '\t'.join(row) + nl
io.open(LOG, 'w', encoding='utf-8', newline='').write(txt)
print('台账追加 v735 复测④')
