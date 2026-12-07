# -*- coding: utf-8 -*-
"""[qprefetch] 交付体检：字数、换行、控制字符（AGENTS §7.1b/1c）。"""
import pathlib
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')

for p in ['build/cb01/qprefetch/NOTES.md', 'ops/radius/v1350-qprefetch/NOTES.md']:
    b = pathlib.Path(p).read_bytes()
    t = b.decode('utf-8')
    ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
    nospace = re.sub(r'\s', '', t)
    cjk = sum(1 for c in t if '\u4e00' <= c <= '\u9fff')
    print('{:<38} {:>6} B  总字符 {:>5}  去空白 {:>5}  汉字 {:>5}  CRLF={} ctrl={}'.format(
        p, len(b), len(t), len(nospace), cjk, b.count(b'\r\n'), len(ctrl)))
    print('    标题行:', [ln.strip()[:24] for ln in t.split('\n') if ln.startswith('## ')])
