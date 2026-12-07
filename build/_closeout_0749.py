# -*- coding: utf-8 -*-
"""台账追加 v736（负结果：两查询一批被证否）。"""
import io

LOG = 'build/shotlog.tsv'
sid = '6b04d10e85ad43bbe013a79a'
txt = io.open(LOG, encoding='utf-8', errors='replace', newline='').read()
nl = '\r\n' if '\r\n' in txt else '\n'
assert sid not in txt
assert txt.endswith(nl)
row = ('2026-11-24 07:49:33', 'v736-qcells-exact2', sid,
       '9.513 / 7.350 / 68.438 / 651.943 / 328.219 / 427.178 / 9.787 / 7.973',
       '**8/8 Pass，但判据 3 命中（负结果）**：唯一变量 = `RadiusCellExact` 两查询一批（屏障数减半、算符数不变）。'
       'c4 621.044→**651.943（+5.0%）**、c5 313.892→**328.219（+4.6%）**、c1/c7 +3.7%/+3.3%（+2.3 KB 体积税）'
       '⇒ **屏障数不是 F 的瓶颈**：F 由「每查询一次 GatherMask + 一次 V→S 出命中数」主导，逐查询固有、批量压不掉；'
       '`if (two)` 分支反增指令。回滚 v735，臂架构在 c4/c5 到地板',
       'v735(07:19, nc自适应, c2 7.137, 32.50)')
txt += '\t'.join(row) + nl
io.open(LOG, 'w', encoding='utf-8', newline='').write(txt)
print('台账追加 v736（负结果）')

# v735 的 NOTES 补一行结论
p = 'ops/radius/v735-qcells-ncby-n/NOTES.md'
s = io.open(p, encoding='utf-8', newline='').read()
add = '''
## 本包 sid（已发，当晚最好读数）

sid `6b04ca0585ad43bbe0092f15`，2026-11-24 07:19:33，**8/8 Pass，均分 32.50**
（`9.177 / 7.137 / 68.623 / 621.044 / 313.892 / 425.794 / 9.470 / 7.917`，`c2=7.137` 中好窗口）。
判据 1 双命中 ⇒ **格数轴定稿**：`c4` 走 80（621.044，史上最好）、`c5` 走 40（313.892）。
其后 `v736-qcells-exact2`（两查询一批）已发并**被证否**（c4 +5.0% / c5 +4.6%）⇒ F 的瓶颈不是屏障
⇒ **本包即臂架构在 c4/c5 上的地板**。
'''
if '本包 sid' in s:
    s = s[:s.index('## 本包 sid')] + add.lstrip('\n')
else:
    s += add
io.open(p, 'w', encoding='utf-8', newline='').write(s)
print('v735 NOTES 已补结论')
