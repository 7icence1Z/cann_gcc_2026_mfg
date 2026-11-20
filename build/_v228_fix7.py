# -*- coding: utf-8 -*-
"""§4 的门禁原文块补上围栏（注入时把 ``` 丢了，Markdown 会把整段当正文）。"""
import io
import os

P = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                 'ops', 'radius', 'v228-ycand', 'NOTES.md')
s = io.open(P, 'r', encoding='utf-8').read()
start = '$ python tools/pre_submit.py ops/radius/v228-ycand --base ops/radius/v218-wrapscan\n'
end = '[exit] 1   [elapsed] 4.1 s\n'
i = s.index(start)
j = s.index(end, i) + len(end)
assert s[i - 4:i] != '```\n', '前面已经有围栏了？'
assert s[j:j + 4] != '```\n', '后面已经有围栏了？'
block = s[i:j]
s2 = s[:i] + '```\n' + block + '```\n' + s[j:]
assert '\r' not in s2
ctrl = sorted({ord(c) for c in s2 if ord(c) < 0x20 and c not in '\n\t'})
assert not ctrl, ctrl
io.open(P, 'w', encoding='utf-8', newline='\n').write(s2)
print('围栏已补；NOTES = %d B' % len(s2.encode('utf-8')))
