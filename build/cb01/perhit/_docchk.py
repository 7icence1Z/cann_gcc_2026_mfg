# -*- coding: utf-8 -*-
"""_docchk.py —— 三份文档的体检：CR/控制字符/md5/行数 + 「⑨ 仍写成待定」的残留扫描。"""
import hashlib
import io
import os

ROOT = r'D:\cann_gcc_2026_mfg'
FILES = [
    r'build\cb01\perhit\NBFP16.md',
    r'build\cb01\perhit\HITPAD.md',
    r'ops\radius\v1594-hitpad\NOTES.md',
]
BAD = [u'\u9700\u8981\u5e73\u53f0', u'\u5f85\u5b9a']
lines = []
for rel in FILES:
    p = os.path.join(ROOT, rel)
    b = open(p, 'rb').read()
    t = b.decode('utf-8')
    cr = t.count(chr(13))
    ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
    md5 = hashlib.md5(b).hexdigest().upper()
    lines.append(u'%-42s %7d B  %4d 行  CR=%d  ctrl=%d  md5 %s'
                 % (rel, len(b), t.count(chr(10)), cr, len(ctrl), md5))
    for i, ln in enumerate(t.split(chr(10))):
        if u'\u2468' in ln and any(k in ln for k in BAD):
            lines.append(u'   \u26a0 L%d: %s' % (i + 1, ln.strip()[:150]))
out = chr(10).join(lines)
io.open(r'build\cb01\perhit\_docchk.txt', 'w', encoding='utf-8', newline=chr(10)).write(out + chr(10))
print('written')
