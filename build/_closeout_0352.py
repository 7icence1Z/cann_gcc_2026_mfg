# -*- coding: utf-8 -*-
import io

LOG = 'build/shotlog.tsv'
sid = '6b0498d085ad43bbe0beb50a'
txt = io.open(LOG, encoding='utf-8', errors='replace', newline='').read()
nl = '\r\n' if '\r\n' in txt else '\n'
assert sid not in txt, 'sid 已在台账'
if not txt.endswith(nl):
    txt += nl
row = ('2026-11-24 03:49:35', 'v727-cellmask64', sid,
       '8.833 / 7.093 / 69.644 / 1044.877 / 529.030 / 413.285 / 9.273 / 7.433',
       '**8/8 Pass**；掩码合并 32 位字→64 位字（V→S 读次数减半，探针 v727x 已验证位序）。'
       'c4 1122.353→1044.877(−6.9%)、c5 550.630→529.030(−3.9%)、c3 69.644/c6 413.285 不动。'
       '均分 32.51（窗口同时转好：c2 7.557→7.093）。**判据 2 命中：c5 只动 3.9% ⇒「标量掩码段占 c5 一半」被否**',
       '同窗对照 v726(03:19)、v725(02:49)')
txt += '\t'.join(row) + nl
io.open(LOG, 'w', encoding='utf-8', newline='').write(txt)
print('台账追加 v727')
