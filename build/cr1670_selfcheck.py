# -*- coding: utf-8 -*-
"""cr1670 交付物自检：CRLF / 控制字符 / 体积 / md5 / 既有文件未被触碰。"""
import hashlib
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
NEW = ['build/cr1670_design.py', 'build/cr1670_VERDICT.md']

bad = 0
for rel in NEW:
    p = os.path.join(ROOT, rel)
    raw = io.open(p, 'rb').read()
    txt = raw.decode('utf-8')
    crlf = raw.count(b'\r\n')
    ctrl = [c for c in txt if ord(c) < 0x20 and c not in '\n\t']
    h = hashlib.md5(raw).hexdigest().upper()
    print('%-28s %7d B  md5 %s  CRLF=%d  ctrl=%d' % (rel, len(raw), h, crlf, len(ctrl)))
    if crlf or ctrl:
        bad += 1

# 血统包四个文件必须逐字节未变
FROZEN = [
    ('ops/radius/v940-c2vec/op_kernel/radius.cpp', 134063, '3FDCDA816CE866E4E122719D2524F237'),
    ('ops/radius/v940-c2vec/op_host/radius.cpp', 12394, '0EF3BB2B99F536484B11AAAA63611DA5'),
    ('ops/radius/v940-c2vec/op_kernel/radius_tiling.h', 1562, '1036A15004028CF2B3069319C56A7618'),
    ('ops/radius/v940-c2vec/op_kernel/tiling_key_radius.h', 322, '617ECDA0A215F355F7493123EB2FEFC3'),
    ('ops/radius/v1640-cellsplit/op_kernel/radius.cpp', 146240, 'DF75BDD4BF106875415D11E3394D8609'),
]
print('')
for rel, sz, md in FROZEN:
    p = os.path.join(ROOT, rel.replace('/', os.sep))
    if not os.path.isfile(p):
        print('  MISSING %s' % rel)
        bad += 1
        continue
    raw = io.open(p, 'rb').read()
    h = hashlib.md5(raw).hexdigest().upper()
    ok = (len(raw) == sz and h == md)
    print('  %-52s %s  %7d B  %s' % (rel, 'OK ' if ok else 'DRIFT', len(raw), h))
    if not ok:
        bad += 1

print('')
print('RESULT: %s' % ('CLEAN' if bad == 0 else 'PROBLEM %d' % bad))
print('包目录 ops/radius/v1670-cellruns 不存在：%s' % (not os.path.isdir(
    os.path.join(ROOT, 'ops', 'radius', 'v1670-cellruns'))))
