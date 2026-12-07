# -*- coding: utf-8 -*-
"""Drop the fully-superseded 2026-11-23 21:1x section block from AGENTS.md
   to get back under the injection budget.  Also report the new size."""
import hashlib
import io
import os
import re

ROOT = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(ROOT, '..', '..', '..'))
p = os.path.join(REPO, 'AGENTS.md')

raw0 = open(p, 'rb').read()
txt = io.open(p, encoding='utf-8', newline='').read()
n0 = len(raw0)

START = '### 上一截面：2026-11-23 21:1x'
END = '### 0.1 \u00b5s \u683c\u7684\u5206\u89e3'

i = txt.find(START)
j = txt.find(END)
assert i >= 0, 'start marker not found'
assert j > i, 'end marker not found after start'
block = txt[i:j]
assert 'v648' in block and 'cannjudge.py rank' in block, 'block looks wrong'

# Replace with a one-line pointer so nothing becomes unreachable silently.
POINTER = (
    '### 上一截面：2026-11-23 21:1x（`v648` 32.61 那发）—— **\u5df2\u6574\u5757\u642c\u8d70**\n'
    '\n'
    '> \u90a3\u4e00\u622a\u9762\u7684\u9010\u683c\u8bfb\u6570\u4e0e\u699c\u5355\u5feb\u7167\u5df2\u88ab `v735`\u3001`v940` \u4e24\u4ee3\u8d85\u8d8a\uff0c'
    '\u4e14\u539f\u6587\u4e0e `FACTS.md` \u00a722 \u91cd\u590d\u3002\n'
    '> **\u73b0\u884c\u57fa\u51c6 = `v940-c2vec`\uff08\u5747\u5206 33.595\uff09**\uff0c\u9010\u683c \u00b5s \u4e0e `tbest` \u89c1 `AGENTS.md` \u00a70 \u4e0e `FACTS.md` \u00a756\u3002\n'
    '> \u65e7\u8bfb\u6570\u8981\u67e5\u7684\u8bdd\uff1a`build/overnight/ARCHIVE_AGENTS_1120.md` \u4e0e `FACTS.md` \u00a722\u3002\n'
    '\n'
)

new = txt[:i] + POINTER + txt[j:]
io.open(p, 'w', encoding='utf-8', newline='\n').write(new)
raw = open(p, 'rb').read()
t2 = raw.decode('utf-8')
ctrl = [c for c in t2 if ord(c) < 0x20 and c not in '\n\t']
print('AGENTS.md %d -> %d B (delta %+d)  lines %d  CRLF=%d ctrl=%d md5=%s'
      % (n0, len(raw), len(raw) - n0, raw.count(b'\n'),
         raw.count(b'\r\n'), len(ctrl), hashlib.md5(raw).hexdigest().upper()))
print('budget headroom vs 65 140 :', 65140 - len(raw))
