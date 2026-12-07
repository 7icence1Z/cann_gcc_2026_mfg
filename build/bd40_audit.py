# -*- coding: utf-8 -*-
"""v1700-bd40 的字节体检：CRLF / 控制字符 / md5 / 源码体积 / 违禁关键字。"""
import hashlib
import pathlib
import sys

sys.stdout.reconfigure(encoding='utf-8')
root = pathlib.Path(r'D:\cann_gcc_2026_mfg\ops\radius\v1700-bd40')
tot = 0
for p in sorted(root.rglob('*')):
    if not p.is_file():
        continue
    b = p.read_bytes()
    if p.suffix in ('.cpp', '.h'):
        tot += len(b)
    ctrl = [c for c in b if c < 0x20 and c not in (10, 9)]
    print('%-56s %7d B  md5 %s  CRLF=%d  ctrl=%d'
          % (p.relative_to(root).as_posix(), len(b), hashlib.md5(b).hexdigest().upper(),
             b.count(b'\r\n'), len(ctrl)))
print('源码 .cpp/.h 合计 = %d B  (< 390 KB: %s)' % (tot, tot < 390 * 1024))
for kw in ('PRINTF', 'getenv', 'printf', 'KERNEL_TASK_TYPE'):
    hit = [p.name for p in root.rglob('*') if p.is_file() and p.suffix in ('.cpp', '.h', '.md')
           and kw.encode() in p.read_bytes()]
    print('%-16s -> %s' % (kw, hit or 'none'))
