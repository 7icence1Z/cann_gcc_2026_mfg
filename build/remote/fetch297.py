# -*- coding: utf-8 -*-
"""Fetch UT artefacts from the CPU instance to build/remote/v297ut/ (UTF-8, LF)."""
import io, os, subprocess, sys

TID = 'A3A58531756B844F3AA35E874E46A7F2'
CDP = 'build/remote/cdp.mjs'
OUT = 'build/remote/v297ut'
REMOTE_ROOT = '/mnt/workspace/radius_ut/'

PAIRS = [
    ('out/big_bn16.out.txt', 'big_bn16.out.218.txt'),
    ('out297/big_bn16.out.txt', 'big_bn16.out.297.txt'),
    ('out297/big_bn16.in.txt', 'big_bn16.in.297.txt'),
    ('out/x1y2_bn2.out.txt', 'x1y2_bn2.out.218.txt'),
    ('out297/x1y2_bn2.out.txt', 'x1y2_bn2.out.297.txt'),
    ('out297/x2y1_bn2.out.txt', 'x2y1_bn2.out.297.txt'),
    ('out/x2y1_bn2.out.txt', 'x2y1_bn2.out.218.txt'),
]

os.makedirs(OUT, exist_ok=True)
for remote_rel, local_name in PAIRS:
    r = subprocess.run(['node', CDP, 'fetch', TID, REMOTE_ROOT + remote_rel],
                       capture_output=True, cwd='.')
    body = r.stdout.decode('utf-8', 'replace')
    if body.startswith('HTTP '):
        print('FAIL', remote_rel, body.strip()[:60])
        continue
    p = os.path.join(OUT, local_name)
    io.open(p, 'w', encoding='utf-8', newline='\n').write(body if body.endswith('\n') else body + '\n')
    print('ok  %-26s %7d B  %d lines' % (local_name, len(body.encode('utf-8')), body.count('\n')))
