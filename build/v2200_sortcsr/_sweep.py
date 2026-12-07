# -*- coding: utf-8 -*-
"""一次性扫形状：只跑 B 列（本包 bn=40），看 CSR 臂到底在哪些 (n,m,k,r) 上被 `picked`。"""
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
exe = os.path.join(HERE, '_B_v2200.exe')
assert os.path.exists(exe), exe

ROWS = []
for n in (8192, 16384, 32768, 49152, 57344):
    for m in (1024, 2048, 4096):
        for rr in (0.10, 0.20):
            ROWS.append((n, m, rr))

for (n, m, rr) in ROWS:
    args = ['%d' % n, '%d' % m, '3', '64', '%.6f' % rr, '1', '0', '0', '0']
    out = os.path.join(HERE, '_sweep.bin')
    p = subprocess.run([exe, out] + args, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=900)
    s = (p.stdout or '') + (p.stderr or '')
    mb = re.search(r'ok=(\d+).*?arm=(\d+) sprun=(\d+)', s)
    print('n=%-6d m=%-5d r=%.2f  ->  %s' % (n, m, rr, mb.group(0) if mb else s[:120]))
