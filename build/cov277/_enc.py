# -*- coding: utf-8 -*-
"""把 Tee-Object 写出的 UTF-16 门禁/发射日志转成 UTF-8（本仓文档统一 LF + UTF-8）。"""
import io
import os

for p in ('build/cov277/gate_out.txt', 'build/cov277/fire_out.txt',
          'build/cov276/gate_out.txt', 'build/cov276/fire_out.txt'):
    if not os.path.exists(p):
        print('skip (missing)', p)
        continue
    b = open(p, 'rb').read()
    if b[:2] in (b'\xff\xfe', b'\xfe\xff'):
        t = b.decode('utf-16')
        io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
        print('converted %-32s %7d -> %7d B' % (p, len(b), len(t.encode('utf-8'))))
    else:
        print('already utf-8 %-30s %7d B' % (p, len(b)))
