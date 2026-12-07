# -*- coding: utf-8 -*-
"""_chk.py —— 交付前体检：字节数 / CRLF / 控制字符 / md5。"""
import hashlib
import io
import os

FILES = [
    r'ops\radius\v1594-hitpad\op_kernel\radius.cpp',
    r'ops\radius\v1594-hitpad\NOTES.md',
    r'build\cb01\perhit\HITPAD.md',
]
rows = []
for p in FILES:
    b = open(p, 'rb').read()
    t = b.decode('utf-8')
    bad = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
    rows.append('%s\n  %d B | CR=%d | ctrl=%d | md5=%s' % (
        p, len(b), b.count(b'\r'), len(bad), hashlib.md5(b).hexdigest().upper()))
print('\n'.join(rows))
# 花括号平衡（只对内核）
k = open(FILES[0], 'rb').read().decode('utf-8')
print('kernel braces: {=%d }=%d' % (k.count('{'), k.count('}')))
print('U+FFFD' in k, 'U+FFFD' in io.open(r'ops\radius\v1594-hitpad\NOTES.md', encoding='utf-8').read())
