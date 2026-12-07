# -*- coding: utf-8 -*-
"""b38 交付自检：字节/行/md5 + 换行与控制字符体检。"""
import sys, hashlib, pathlib
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

files = ['build/b38/REPORT.md', 'build/b38/calc.py', 'build/b38/show.py']
bad = 0
for f in files:
    p = pathlib.Path(f)
    b = p.read_bytes()
    txt = b.decode('utf-8')
    crlf = b.count(b'\r\n')
    cr = b.count(b'\r') - crlf
    ctrl = [c for c in txt if ord(c) < 0x20 and c not in '\n\t']
    fffd = txt.count('\ufffd')
    lines = txt.count('\n')
    print('%-22s %6d B  %4d 行  md5 %s  CRLF=%d  bareCR=%d  ctrl=%d  U+FFFD=%d'
          % (f, len(b), lines, hashlib.md5(b).hexdigest(), crlf, cr, len(ctrl), fffd))
    if crlf or cr or ctrl or fffd:
        bad += 1
        print('   !! 体检不干净')
# 逐字符检查常见被 PowerShell 吃掉的字符
for f in files:
    txt = pathlib.Path(f).read_text(encoding='utf-8')
    for ch, name in [('\x0b', 'VT'), ('\x08', 'BS'), ('\x00', 'NUL')]:
        if ch in txt:
            print('   !! %s 含 %s' % (f, name))
            bad += 1
print()
print('RESULT: %s' % ('OK 全部干净' if bad == 0 else 'FAIL %d 处' % bad))
