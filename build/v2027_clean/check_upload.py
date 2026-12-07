# -*- coding: utf-8 -*-
"""v2027-clean-sched1 上传面四项体检：体积 / 换行 / 硬编码残留 / workspace。"""
import hashlib, io, os, sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

PKG = os.path.join('ops', 'radius', 'v2027-clean-sched1')
FILES = [('op_host/radius.cpp', 'op_host/radius.cpp'),
         ('op_kernel/radius.cpp', 'op_kernel/radius.cpp'),
         ('op_kernel/radius_tiling.h', 'op_kernel/radius_tiling.h'),
         ('op_kernel/tiling_key_radius.h', 'op_kernel/tiling_key_radius.h')]
LIMIT = 385 * 1024
total = 0
print('%-32s %10s  %8s  %5s  %s' % ('file', 'bytes', 'lines', 'CRLF', 'md5'))
for _, rel in FILES:
    p = os.path.join(PKG, rel.replace('/', os.sep))
    raw = open(p, 'rb').read()
    total += len(raw)
    crlf = raw.count(b'\r\n')
    md5 = hashlib.md5(raw).hexdigest().upper()
    txt = raw.decode('utf-8')
    n = txt.count('\n')
    print('%-32s %10d  %8d  %5d  %s' % (rel, len(raw), n, crlf, md5))
print('-' * 78)
print('4 文件合计 = %d B = %.1f KB   限额 385 KB = %d B   余量 = %d B'
      % (total, total / 1024.0, LIMIT, LIMIT - total))
print('判定：', 'OK（< 385 KB）' if total < LIMIT else '**超标**')

host = io.open(os.path.join(PKG, 'op_host', 'radius.cpp'), encoding='utf-8').read()
print('\nworkspace 行：')
for ln, line in enumerate(host.split('\n'), 1):
    if 'currentWorkspace' in line or 'SetScheduleMode' in line:
        print('  L%d: %s' % (ln, line.strip()))
