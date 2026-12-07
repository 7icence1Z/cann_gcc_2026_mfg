# -*- coding: utf-8 -*-
"""把 v875-lay3072 这一发写进台账（唯一写入口，避免 PowerShell 引号毁行）。"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
P = ROOT / 'build' / 'shotlog.tsv'

ROW = ('2026-11-25 11:05\tv875-lay3072\t6b06504885ad43bbe0874aad\t'
       '8.930 / 7.313 / 74.348 / 612.535 / 367.694 / 382.387 / 9.377 / 7.687\t'
       '[两发拆分第 1 发 · 纯布局] slab 2048->1024 且 packet 2048->1024（capacity 4096->2048），'
       '为第 2 发双查询链腾 UB。**语义全绿**（golden 跨包 8/8 逐字节相同、_suite_cells 8/8、_suite_vec 29/29）'
       '但**布局税集中在 c5**：c4 +2.1%、c5 **+41.3%**、c6 0.0% ⇒ 与 v871(packet512, c5 412.7) '
       '连成单调曲线 packet 2048/1024/512 = c5 260.2/367.7/412.7 ⇒ **c5 的 fast-path 需要 used≈packet+slab 足够大**；'
       'capacity=packet+slab 是硬耦合 ⇒ **「缩 capacity + 双链交叠」路线按实测关闭**，'
       '第 2 发改走位图 QT 版（不动 packet/slab）。')

t = P.read_text(encoding='utf-8')
assert not t.endswith('\n\n')
if not t.endswith('\n'):
    t += '\n'
lines = t.split('\n')
# 末尾可能有一个空串（以 \n 结尾）
body = [l for l in lines if l.strip() != '']
assert not any('v875-lay3072' in l for l in body), '已记过'
t = '\n'.join(body) + '\n' + ROW + '\n'
assert '\r' not in t
P.write_text(t, encoding='utf-8', newline='\n')
print('appended; rows =', len([l for l in P.read_text(encoding='utf-8').split('\n') if l.strip()]) - 1)
