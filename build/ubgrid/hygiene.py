# -*- coding: utf-8 -*-
"""体检：build/ubgrid 下所有文本产物的字节/行数/md5 + 编码与括号自检（只读）。"""
import glob
import hashlib
import io
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
BAD = []
STR = re.compile(r"'[^'\n]*'|\"[^\"\n]*\"")     # 粗剥单/双引号串，免得代码串里的花括号算进来
print('%-22s %8s %6s %-32s %s' % ('file', 'bytes', 'lines', 'md5', 'checks'))
for p in sorted(glob.glob(os.path.join(HERE, '*.py')) + glob.glob(os.path.join(HERE, '*.md'))
                + glob.glob(os.path.join(HERE, '*.out'))):
    raw = open(p, 'rb').read()
    txt = raw.decode('utf-8')
    name = os.path.basename(p)
    crlf = raw.count(b'\r\n')
    cr = raw.count(b'\r') - crlf
    fffd = txt.count('\ufffd')
    ctrl = [c for c in txt if ord(c) < 0x20 and c not in '\n\t']
    braces = txt.count('{') - txt.count('}')
    bare = STR.sub("''", txt)
    braces = bare.count('{') - bare.count('}')
    checks = 'CRLF=%d CR=%d FFFD=%d CTRL=%d' % (crlf, cr, fffd, len(ctrl))
    if name.endswith('.py'):
        checks += ' brace=%+d' % braces
        if braces != 0:
            BAD.append('%s brace=%+d' % (name, braces))
    if crlf or cr or fffd or ctrl:
        BAD.append('%s encoding' % name)
    print('%-22s %8d %6d %-32s %s'
          % (name, len(raw), txt.count('\n'), hashlib.md5(raw).hexdigest(), checks))
print('RESULT: %s' % ('CLEAN' if not BAD else 'BAD ' + '; '.join(BAD)))
