# -*- coding: utf-8 -*-
"""[v1260] 把 NOTES.md 里的内核 md5 / 字节数 / 行数 / prefire 调用口径同步到当前值。"""
import pathlib
import sys

p = pathlib.Path('ops/radius/v1260-celltaildma/NOTES.md')
t = p.read_text(encoding='utf-8')
before = t

t = t.replace('A9E8AEA8E3708898215B7F96CDD9063A', '705952C4372837A8E1B40100E53CC8D6')
t = t.replace('**137 378 B**（+3 315 B，全是注释与代码）',
              '**138 261 B**（+4 198 B，绝大部分是注释）')
t = t.replace('2 246 行', '2 252 行')
t = t.replace('`A9E8AEA8E3708898215B7F96CDD9063A`（137 378 B）',
              '`705952C4372837A8E1B40100E53CC8D6`（138 261 B）')
t = t.replace('0 err / 2 warn（新增 `V_S(0)` 事件',
              '0 err / 2 warn（55 行新增/改动；新增 `V_S(0)` 事件')
t = t.replace('--parent=ops\\radius\\v940-c2vec` |',
              'ops\\radius\\v1260-celltaildma --parent=ops\\radius\\v940-c2vec` |')
p.write_text(t, encoding='utf-8', newline='\n')

b = p.read_bytes()
print('bytes=%d CRLF=%d changed=%s' % (len(b), b.count(b'\r\n'), t != before))
for ln in t.split('\n'):
    if '705952C4' in ln or '138 261' in ln or '55 行' in ln:
        print('  |', ln.strip()[:130])
sys.exit(0)
