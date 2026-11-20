# -*- coding: utf-8 -*-
"""彻底删掉幻行：SHOTLOG(tsv) 与 SHOTS.md 同时清，再重生成。
（collect() 的四个来源里这两个会互相喂，只清一个会被另一个重新生成回去。）"""
import io
import subprocess
import sys

SID = '6afc8f846bd0f9be371d5c3a'
FILES = ['build/shotlog.tsv', 'ops/radius/SHOTS.md']

for path in FILES:
    t = io.open(path, encoding='utf-8', newline='').read()
    lines = t.split('\n')
    keep = [l for l in lines if SID not in l]
    n = len(lines) - len(keep)
    print(path, 'drop', n, 'line(s)')
    assert n <= 1, n
    with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(keep))

r = subprocess.run(['python', 'tools/shots.py', 'table', '--tsv', '--md'],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
print(r.stdout.strip().split('\n')[-2:])
t = io.open('build/shotlog.tsv', encoding='utf-8', newline='').read()
print('phantom in tsv:', SID in t, '| rows:', len([l for l in t.split('\n') if l.strip()]) - 1)
r = subprocess.run(['python', 'tools/shots_verify.py'], capture_output=True,
                   text=True, encoding='utf-8', errors='replace')
print('verify rc =', r.returncode, '|', (r.stdout or '').strip().split('\n')[-1])
sys.exit(0 if r.returncode == 0 else 1)
