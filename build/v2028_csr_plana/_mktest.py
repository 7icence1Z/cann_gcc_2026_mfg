# -*- coding: utf-8 -*-
"""把 build/v2026_grand/test_csr40.py 复制成 build/v2028_csr_plana/test_csr40.py（LF-only，改 PKG）。"""
import io
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SRC = os.path.join(ROOT, 'build', 'v2026_grand', 'test_csr40.py')
DST = os.path.join(HERE, 'test_csr40.py')

s = io.open(SRC, 'r', encoding='utf-8', newline='').read()
assert "PKG = 'v2026-grand-us4-csr'" in s
s = s.replace("PKG = 'v2026-grand-us4-csr'", "PKG = 'v2028-csr-plana'")
s = s.replace(
    '"""v2026 · 40 线程真同步对拍（从 build/v2023_csr/test_csr40.py 复制并改 PKG）',
    '"""v2028 · 40 线程真同步对拍（从 build/v2026_grand/test_csr40.py 复制并改 PKG）')
s = s.replace('用法： python -B build\\\\v2023_csr\\\\test_csr40.py',
              '用法： python -B build\\\\v2028_csr_plana\\\\test_csr40.py')
assert 'v2026-grand-us4-csr' not in s, 'still references old pkg'
io.open(DST, 'w', encoding='utf-8', newline='\n').write(s)
b = io.open(DST, 'rb').read()
print('wrote %s  %d B  CRLF=%d' % (DST, len(b), b.count(b'\r\n')))
