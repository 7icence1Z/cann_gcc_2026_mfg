# -*- coding: utf-8 -*-
"""把三个新包的文本文件统一成 LF（远端 `bash: $'\\r'` 硬规则，见 pre_submit A6）。

坑：Python 的 `Path.write_text()` 在 Windows 上按 os.linesep 换行 ⇒ 写出来是 CRLF。
本仓库的上传文件必须是 LF。这里用二进制读写显式替换，不经过文本模式。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PKGS = ['v196b-emeter-end', 'v198-localj', 'v199-localboth']
TEXT_EXT = {'.cpp', '.h', '.txt', '.md'}

bad = 0
for p in PKGS:
    d = ROOT / 'ops' / 'radius' / p
    if not d.is_dir():
        print('MISS %s' % p)
        bad += 1
        continue
    for f in sorted(d.rglob('*')):
        if not f.is_file() or f.suffix not in TEXT_EXT:
            continue
        b = f.read_bytes()
        n = b.count(b'\r\n')
        if n:
            f.write_bytes(b.replace(b'\r\n', b'\n'))
            print('LF-fix %-22s %-34s CRLF %d -> 0' % (p, str(f.relative_to(d)), n))
        else:
            print('ok     %-22s %-34s' % (p, str(f.relative_to(d))))
sys.exit(1 if bad else 0)
