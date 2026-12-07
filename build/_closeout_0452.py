# -*- coding: utf-8 -*-
import io

LOG = 'build/shotlog.tsv'
sid = '6b04a6e085ad43bbe0d5312d'
txt = io.open(LOG, encoding='utf-8', errors='replace', newline='').read()
nl = '\r\n' if '\r\n' in txt else '\n'
assert sid not in txt, 'sid 已在台账'
if not txt.endswith(nl):
    txt += nl
row = ('2026-11-24 04:49:35', 'v730-qcells-chunk512', sid,
       '9.070 / 7.340 / 69.367 / 834.957 / 391.333 / 426.843 / 9.500 / 7.997',
       '**8/8 Pass**；唯一变量 = 查询块 128→512（点重扫遍数 c4 192→64）。'
       'c4 917.673→834.957(−9.0%)、c5 391.333(−0.7%，与预测「c5 本就 1 块」一致)；'
       '四个 µs 格全线 +5%（c2 6.997→7.340 是窗口计）⇒ 均分 32.00 是坏窗口读数。'
       '结构性判据 2 命中（750<c4<880）：块 512 有效但小于模型，定稿',
       '同窗对照 v728(04:19，32.73，好窗口)')
txt += '\t'.join(row) + nl
io.open(LOG, 'w', encoding='utf-8', newline='').write(txt)
print('台账追加 v730')
