# -*- coding: utf-8 -*-
"""把 AGENTS.md 里两块**自带「已被取代，只读存档」标签**的历史截面移入归档文件，换回注入预算。

背景：我刚重写 §0 顶部块（撤销「256 B 对齐」定罪）后 AGENTS.md = 65975 B > 65536 B 注入预算
⇒ 注入时被**静默截断**到 65243 B（切掉了 §9 红线尾部）。本脚本把两块已过期的历史截面
搬到 `build/overnight/ARCHIVE_AGENTS_1119.md` §C（内容逐字保留，只是不再占注入预算），
在原位留一行指针。纪律依据在本文件 §0 自己写的那条：「超过注入预算 ⇒ 尾部会被静默截断
⇒ 只留仍然有效的东西在这里」。
"""
import io, sys

sys.stdout.reconfigure(encoding='utf-8')
P = r'D:\cann_gcc_2026_mfg\AGENTS.md'
A = r'D:\cann_gcc_2026_mfg\build\overnight\ARCHIVE_AGENTS_1119.md'

lines = io.open(P, encoding='utf-8', newline='').read().split('\n')


def find(sub, start=0):
    hits = [i for i in range(start, len(lines)) if sub in lines[i]]
    assert len(hits) >= 1, '锚点没找到: %s' % sub
    return hits[0]


# 块 1 = 22:20 收口块（标题行 … 到 20:5x 标题前一行）
s1 = find('🚀🚀🚀 2026-11-19 22:20')
e1 = find('🕘 2026-11-19 20:5x')
# 块 2 = 20:5x 块（… 到 19:3x 破局块前一行）
e2 = find('2026-11-19 19:3x 破局块')
assert s1 < e1 < e2, '区间顺序错: %d %d %d' % (s1, e1, e2)

moved = lines[s1:e2]
print('搬走 line %d..%d = %d 行 / %d B'
      % (s1 + 1, e2, len(moved), sum(len(l.encode('utf-8')) + 1 for l in moved)))

POINTER = ('> （**2026-11-19 22:20 的 8/8 收口块**与**20:5x 的 7/8 截面**已移入 '
           '[归档 §C](build/overnight/ARCHIVE_AGENTS_1119.md) —— 两块都被 11-20 的 🚀 块取代，'
           '逐字原文在归档里，需要回顾时去翻。）')

out = lines[:s1] + [POINTER] + lines[e2:]
txt = '\n'.join(out)
assert '\r' not in txt
ctrl = [c for c in txt if ord(c) < 0x20 and c not in '\n\t']
assert not ctrl, 'ABORT ctrl %r' % ctrl[:8]

old_sz = sum(len(l.encode('utf-8')) + 1 for l in lines)
new_sz = len(txt.encode('utf-8'))
print('AGENTS.md %d B -> %d B （省 %d B；注入余量 %d B）'
      % (old_sz, new_sz, old_sz - new_sz, 65536 - new_sz))
assert new_sz < 65536 - 1500, '余量还太小: %d' % (65536 - new_sz)
io.open(P, 'w', encoding='utf-8', newline='\n').write(txt)

arch = io.open(A, encoding='utf-8', newline='').read()
assert '\r' not in arch
arch = arch.rstrip('\n') + '\n\n---\n\n## §C 2026-11-19 的 22:20 收口块 + 20:5x 的 7/8 截面（2026-11-20 07:0x 从 AGENTS.md 移出，逐字）\n\n' \
       + '\n'.join(moved).rstrip('\n') + '\n'
io.open(A, 'w', encoding='utf-8', newline='\n').write(arch)
print('归档 %s 现 %d B' % (A.split('\\')[-1], len(arch.encode('utf-8'))))
