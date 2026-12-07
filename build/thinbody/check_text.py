# -*- coding: utf-8 -*-
"""文本体检：CRLF / 裸 CR / U+FFFD / 控制字符 / 括号平衡 / 字节+行数+md5。只读，不写。"""
import hashlib
import re
import sys
from pathlib import Path


def check(p):
    b = Path(p).read_bytes()
    t = b.decode('utf-8')
    crlf = b.count(b'\r\n')
    bare = b.count(b'\r') - crlf
    bad = t.count('\ufffd')
    ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
    # 括号平衡（去掉行内注释与字符串里的括号会污染，这里只做粗检 + 逐行累计最小值）
    depth = 0
    mn = 0
    for ch in t:
        if ch == '{':
            depth += 1
        elif ch == '}':
            depth -= 1
            mn = min(mn, depth)
    print(f'{p}')
    print(f'  bytes={len(b)} lines={t.count(chr(10)) + (0 if t.endswith(chr(10)) else 1)} '
          f'md5={hashlib.md5(b).hexdigest()}')
    print(f'  CRLF={crlf} bareCR={bare} U+FFFD={bad} ctrl={len(ctrl)} '
          f'braces={{}}={depth} min={mn}')
    return crlf == 0 and bare == 0 and bad == 0 and not ctrl and depth == 0 and mn >= 0


if __name__ == '__main__':
    ok = True
    for a in sys.argv[1:]:
        ok = check(a) and ok
    print('RESULT: TEXT OK' if ok else 'RESULT: TEXT BAD')
