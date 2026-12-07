# -*- coding: utf-8 -*-
# build/refamily/append8.py -- 把 _sec8.md 接到 REPORT.md 末尾；先截掉上一次被 PowerShell 反引号转义污染的 §8
import io

REP = 'build/refamily/REPORT.md'
SEC = 'build/refamily/_sec8.md'

t = io.open(REP, encoding='utf-8', newline='').read()
t = t.replace('\r', '')
mark = '\n## 8 '
i = t.find(mark)
if i > 0:
    print('truncate REPORT.md at byte', i, '-> restoring', len(t[:i]), 'B')
    t = t[:i]
t = t.rstrip('\n') + '\n'
sec = io.open(SEC, encoding='utf-8', newline='').read().replace('\r', '')
out = t + sec
io.open(REP, 'w', encoding='utf-8', newline='\n').write(out)

b = open(REP, 'rb').read()
body = b.decode('utf-8')
bad = [hex(ord(c)) for c in body if ord(c) < 0x20 and c not in '\n\t']
print('REPORT.md', len(b), 'B  crlf=', b.count(b'\r\n'), ' ctrl=', bad, ' lines=', body.count('\n'))
assert b.count(b'\r\n') == 0 and not bad
