# -*- coding: utf-8 -*-
import io

LOG = 'build/shotlog.tsv'
sid = '6b04ade885ad43bbe0dffe79'
txt = io.open(LOG, encoding='utf-8', errors='replace', newline='').read()
nl = '\r\n' if '\r\n' in txt else '\n'
assert sid not in txt, 'sid 已在台账'
if not txt.endswith(nl):
    txt += nl
row = ('2026-11-24 05:19:35', 'v731-qcells-ncfromm', sid,
       '9.017 / 7.057 / 71.258 / 835.550 / 939.428 / 418.795 / 9.340 / 7.863',
       '**8/8 Pass**；唯一变量 = 格数由 m 推（每格一块）。c4 835.550 不动（规则给 64 格，预测对）；'
       '**c5 391.333→939.428（+140%）**：16 格 ⇒ 只有 16/40 个核有活干（ticket 把一格绑一个核）⇒ 40/16=2.5 与 939/391=2.40 吻合。'
       '均分 31.71。**判据 3 命中 ⇒ 回滚**；并得到硬事实：并行度 = 格数，nc 必须是 40 的倍数才配平',
       '同窗对照 v730(04:49，c5 391.333)')
txt += '\t'.join(row) + nl
io.open(LOG, 'w', encoding='utf-8', newline='').write(txt)
print('台账追加 v731')
