# -*- coding: utf-8 -*-
"""对本次文档改动的所有文件做编码体检：控制字符 / CR / 非法代理 / 行尾空白。"""
import io, sys

FILES = [
    'README.md',
    'AGENTS.md',
    'docs/README.md',
    'docs/05-radius-\u590d\u76d8-1of8\u52307of8-20261120.md',
    'ops/radius/CONTRACT.md',
    'ops/radius/LEDGER.md',
    'ops/radius/SHOTS.md',
    'build/DOCS_INDEX.md',
    'build/overnight/BREAKTHROUGH_1119.md',
    'build/overnight/FIRE_1119.md',
    'ops/radius/v322-unprobe/NOTES.md',
    'ops/radius/v323-batchfirst/NOTES.md',
    'ops/radius/v324-nospin/NOTES.md',
]

bad = 0
for p in FILES:
    raw = io.open(p, 'rb').read()
    txt = raw.decode('utf-8')
    ctrl = sorted({hex(ord(c)) for c in txt if ord(c) < 0x20 and c not in '\n\t'})
    cr = raw.count(b'\r')
    trail = sum(1 for l in txt.split('\n') if l != l.rstrip(' '))
    bom = raw.startswith(b'\xef\xbb\xbf')
    flag = 'OK ' if not (ctrl or cr or trail or bom) else 'BAD'
    if flag == 'BAD':
        bad += 1
    print('%s %-55s bytes=%7d lines=%5d ctrl=%s CR=%d trail=%d bom=%s'
          % (flag, p, len(raw), txt.count('\n') + 1, ctrl or '-', cr, trail, bom))
print('\nBAD files:', bad)
sys.exit(0 if bad == 0 else 1)
