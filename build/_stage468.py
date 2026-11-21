# -*- coding: utf-8 -*-
"""Stage v468-mixaiv sources as LF-only copies for upload to the 910B proj dir.

Local git checkout is CRLF; the box uses LF. Uploading CRLF files would be harmless for the
compiler but makes md5 comparison across sides meaningless, so normalise once here.
"""
import hashlib
import io
import os

SRC = r'D:\cann_gcc_2026_mfg\ops\radius\v468-mixaiv'
DST = r'D:\cann_gcc_2026_mfg\build\devlab\put468'
FILES = [
    'CMakeLists.txt',
    'op_host/CMakeLists.txt',
    'op_host/radius.cpp',
    'op_kernel/CMakeLists.txt',
    'op_kernel/radius.cpp',
    'op_kernel/radius_tiling.h',
    'op_kernel/tiling_key_radius.h',
]
os.makedirs(DST, exist_ok=True)
for f in FILES:
    raw = io.open(os.path.join(SRC, f.replace('/', os.sep)), 'rb').read()
    txt = raw.replace(b'\r\n', b'\n')
    out = os.path.join(DST, f.replace('/', os.sep))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    io.open(out, 'wb').write(txt)
    print('%-28s %8d -> %8d B  md5 %s' % (f, len(raw), len(txt),
                                          hashlib.md5(txt).hexdigest()))
