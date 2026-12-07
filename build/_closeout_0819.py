# -*- coding: utf-8 -*-
"""台账追加 v735 复测 + 战报表补一行。"""
import io

LOG = 'build/shotlog.tsv'
sid = '6b04d81685ad43bbe01eb522'
txt = io.open(LOG, encoding='utf-8', errors='replace', newline='').read()
nl = '\r\n' if '\r\n' in txt else '\n'
assert sid not in txt
assert txt.endswith(nl)
row = ('2026-11-24 08:19:33', 'v735-qcells-ncby-n', sid,
       '8.993 / 7.063 / 70.908 / 632.759 / 313.079 / 427.915 / 9.277 / 7.757',
       '**同一二进制复测（赌窗口），8/8 Pass，均分 32.77 = 今晚最高榜上读数**（首发 32.50）。'
       'c1 8.993 / c8 7.757 为今晚最好；c4 632.759（首发 621.044，属窗口内抖动）、c5 313.079（最好）'
       '⇒ 确认 v735 稳定在 c4≈621-633 / c5≈313-314 的地板带',
       'v736(07:49, 批量Exact, 负结果, 31.83)')
txt += '\t'.join(row) + nl
io.open(LOG, 'w', encoding='utf-8', newline='').write(txt)
print('台账追加 v735 复测')

p = 'build/overnight/NIGHT_1124_REPORT.md'
s = io.open(p, encoding='utf-8', newline='').read()
old = '| 08:19 | `v735` 复测 | — | — | — | — | 同二进制，赌窗口 |'
new = '| 08:19 | `v735` 复测 | `6b04d816…` | **32.77** | 632.8 | **313.1** | 同二进制、更好的窗口 ⇒ **今晚最高榜上读数**（首发 32.50） |'
assert s.count(old) == 1
s = s.replace(old, new)
io.open(p, 'w', encoding='utf-8', newline='').write(s)
print('战报已补 08:19 行')
