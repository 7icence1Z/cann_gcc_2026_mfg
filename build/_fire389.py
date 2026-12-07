# -*- coding: utf-8 -*-
"""等够 30 min 间隔（上一发 22:10:24）→ 发 v389-qb8d3 → 轮询到出结果。"""
import datetime as dt
import io
import subprocess
import sys
import time

PKG = 'v389-qb8d3'
TARGET = dt.datetime(2026, 11, 20, 22, 40, 40)   # 上一发 22:10:24 + 30 min + 余量


def run(args):
    p = subprocess.run([sys.executable, '-X', 'utf8', '-B'] + args,
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    return (p.returncode, (p.stdout or '') + (p.stderr or ''))


now = dt.datetime.now()
if now < TARGET:
    wait = (TARGET - now).total_seconds()
    print('等 %.0f s（不贴 10 min 顶，留余量）' % wait, flush=True)
    time.sleep(wait)

rc, out = run(['tools/cannjudge.py', 'submit', '--problem', 'radius', '--dir', 'ops/radius/' + PKG])
print(out.strip().splitlines()[-1] if out.strip() else '(no output)', flush=True)
sid = None
for tok in out.replace('"', ' ').split():
    if len(tok) == 24 and all(c in '0123456789abcdef' for c in tok):
        sid = tok
print('sid =', sid, flush=True)
if not sid:
    sys.exit(1)

for i in range(30):
    time.sleep(20)
    rc, out = run(['tools/cannjudge.py', 'query', '--sid', sid])
    if 'Running' in out.splitlines()[0]:
        continue
    print(out, flush=True)
    break
else:
    print('仍未出结果:', out[:400])
