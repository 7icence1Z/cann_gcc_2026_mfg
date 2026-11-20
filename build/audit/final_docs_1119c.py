# -*- coding: utf-8 -*-
import io
P = 'AGENTS.md'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r' not in t
old = '**额度：11-18 用尽 50/50；11-19 用 **19** 发（第 93–111 炮），**剩 31**。'
new = '**额度：11-18 用尽 50/50；11-19 用 19 发（第 93–111 炮），剩 31。'
assert old in t
t = t.replace(old, new, 1)
# 收尾那条粗体需要重新闭合检查：该段仍以 ** 结尾
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('AGENTS ok', len(io.open(P, 'rb').read()))
