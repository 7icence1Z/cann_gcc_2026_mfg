# -*- coding: utf-8 -*-
"""建成 ops/radius/v1710-idrow2 = ops/radius/v1231-idrow 的逐字节副本（只复制，不改任何既有文件）。

用途：唯一变量 = 给行向量写路径加"执行计数"插桩。为了让 kernel 文件可逐行 diff，
      先原样复制父包 4 个上传文件（LF-only），随后只在这一个文件里加计数语句。

用法： python -X utf8 -B build\\idrow2\\mk.py
"""
import hashlib
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v1231-idrow')
DST = os.path.join(ROOT, 'ops', 'radius', 'v1710-idrow2')
FILES = [
    'op_kernel/radius.cpp',
    'op_kernel/radius_tiling.h',
    'op_kernel/tiling_key_radius.h',
    'op_host/radius.cpp',
]

if os.path.isdir(DST):
    # 允许重跑（本目录是本炮新建的，不属于冻结区）
    for rel in FILES:
        p = os.path.join(DST, rel)
        if os.path.isfile(p):
            os.remove(p)
else:
    os.makedirs(DST, exist_ok=True)

tot = 0
for rel in FILES:
    s = os.path.join(SRC, rel)
    d = os.path.join(DST, rel)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    raw = io.open(s, 'rb').read()
    assert raw.count(b'\r\n') == 0, (rel, 'src has CRLF')
    io.open(d, 'wb').write(raw)
    tot += len(raw)
    print('%-28s %7d B  md5 %s  crlf %d' % (
        rel, len(raw), hashlib.md5(raw).hexdigest().upper(), raw.count(b'\r\n')))
print('4 文件合计 %d B (%.1f KB)' % (tot, tot / 1024.0))
print('DST =', DST)
