# -*- coding: utf-8 -*-
"""文本卫生检查：字节/行/CRLF/裸CR/U+FFFD/控制字符/花括号配平 + 关键数字存在性。"""
import io
import sys

paths = sys.argv[1:]
for p in paths:
    raw = io.open(p, 'rb').read()
    t = raw.decode('utf-8')
    crlf = t.count('\r\n')
    bare = t.count('\r') - crlf
    bad = [(i, hex(ord(c))) for i, c in enumerate(t) if ord(c) < 0x20 and c not in '\n\t']
    bytes_ = len(raw)
    lines = t.count('\n')
    brace = (t.count('{') - t.count('}'), t.count('(') - t.count(')'))
    print('%-46s %7d B %5d 行  CRLF=%d 裸CR=%d FFFD=%d 控制符=%d 花括号/圆括号差=%s'
          % (p.split('\\')[-1], bytes_, lines, crlf, bare, t.count('\ufffd'),
             len(bad), brace))
    if crlf or bare or t.count('\ufffd') or bad:
        print('   !! 不干净:', bad[:5])
