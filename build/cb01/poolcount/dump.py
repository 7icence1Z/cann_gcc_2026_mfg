# -*- coding: utf-8 -*-
"""从 _run_all.txt 里按档抽取九个量的原始读数，核对 NOTES 表格。"""
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
P = os.path.join(os.path.dirname(os.path.abspath(__file__)), '_run_all.txt')


def slurp(p):
    """PowerShell 的 Tee-Object 默认写 UTF-16LE ⇒ 按 BOM 嗅探。"""
    b = open(p, 'rb').read()
    if b[:2] in (b'\xff\xfe', b'\xfe\xff'):
        return b.decode('utf-16', 'replace')
    return b.decode('utf-8-sig', 'replace')


KEYS = ['\u2460', '\u2461', '\u2462', '\u2463', '\u2464', '\u2465',
        '\u2466', '\u2467', '\u2468', 'box ', 'flush \u65f6',
        'used/n', '\u03a3count', '\u6d4b\u5b9e h']
hdr = ''
for ln in slurp(P).split('\n'):
    s = ln.strip()
    if s[:3] in ('c4 ', 'c5 ') and ('n=' in s):
        hdr = s
        print('')
        print('### ' + s)
        continue
    for k in KEYS:
        if s.startswith(k):
            print('   ' + s)
            break
