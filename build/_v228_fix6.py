# -*- coding: utf-8 -*-
"""A 组块后面补一句：表头 ptr_x == ptr_y 是脚本固定标题，A9 是唯一例外。"""
import io
import os

P = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                 'ops', 'radius', 'v228-ycand', 'NOTES.md')
s = io.open(P, 'r', encoding='utf-8').read()
old = '```\n\nA2/A5 带 `ignore_same=True`'
assert s.count(old) == 1, s.count(old)
new = ('```\n\n'
       '（上表**表头**里的 `ptr_x == ptr_y` 是脚本的固定标题，A9 是唯一例外：它 `x == y` 逐点相同、\n'
       '但批划分 `ptr_x != ptr_y` —— 造这一行正是为了得到 `ptr_x[b] == n`。）\n\n'
       'A2/A5 带 `ignore_same=True`')
s = s.replace(old, new)
assert '\r' not in s
ctrl = sorted({ord(c) for c in s if ord(c) < 0x20 and c not in '\n\t'})
assert not ctrl, ctrl
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('ok  NOTES = %d B' % len(s.encode('utf-8')))
