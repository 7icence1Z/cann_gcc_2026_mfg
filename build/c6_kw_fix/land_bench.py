# -*- coding: utf-8 -*-
"""把 build/c6_kw_fix/v2166_verify.py 落到 build/v2166_verify.py（改为在 build/ 下解析 ROOT）。

同时保证：默认 PKG = v2166-c6-csr-kw、OUTD = build/v2166_verify_out、仍支持 PKG/PKGROOT 覆盖。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SRC = os.path.join(HERE, 'v2166_verify.py')
DST = os.path.join(ROOT, 'build', 'v2166_verify.py')

EDITS = [
    ('ROOT 改回 build/ 下解析', 1,
     "ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))\n",
     "ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))\n"),
    ('OUTD 用本包自己的目录', 1,
     "OUTD = os.path.join(ROOT, 'build', 'c6_kw_fix', 'out')\n",
     "OUTD = os.path.join(ROOT, 'build', 'v2166_verify_out')\n"),
]

txt = open(SRC, encoding='utf-8', newline='').read()
for name, cnt, old, new in EDITS:
    got = txt.count(old)
    if got != cnt:
        print('ANCHOR FAIL: %s want=%d got=%d' % (name, cnt, got))
        sys.exit(1)
    txt = txt.replace(old, new)
    print('  [OK] %s' % name)
if 'v2166-c6-csr-kw' not in txt:
    print('ANCHOR FAIL: 默认 PKG 不是 v2166-c6-csr-kw'); sys.exit(1)
if b'\r\n' in txt.encode('utf-8'):
    print('FAIL: CRLF'); sys.exit(1)
with open(DST, 'w', encoding='utf-8', newline='\n') as f:
    f.write(txt)
print('wrote %s (%d B)' % (DST, len(txt.encode('utf-8'))))
print('RESULT: OK')
