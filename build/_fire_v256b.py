# -*- coding: utf-8 -*-
"""补发 v256（第 32 炮）。先 sync ⇒ 用 `build/shotlog.tsv` 的**真实发射时刻**做 630 s 间隔判定。"""
import datetime
import io
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')
PKG = ROOT / 'ops/radius/v256-row0local'
FLOOR = 630
CZ = datetime.timezone(datetime.timedelta(hours=8))

subprocess.run([sys.executable, str(ROOT / 'tools/shots.py'), 'sync'], cwd=str(ROOT),
               capture_output=True, text=True, errors='replace')
rows = [l for l in io.open(ROOT / 'build/shotlog.tsv', encoding='utf-8', newline='').read()
        .replace('\r\n', '\n').split('\n') if l.strip() and not l.startswith('#')]
print('台账 %d 行；最后一行 = %s' % (len(rows), rows[-1]))
last = datetime.datetime.strptime(rows[-1].split('\t')[0], '%Y-%m-%d %H:%M:%S').replace(tzinfo=CZ)
now = datetime.datetime.now(CZ)
gap = (now - last).total_seconds()
print('距最后一炮 %.0f s（下限 %d s）' % (gap, FLOOR))
if gap < FLOOR + 20:
    wait = FLOOR + 20 - gap
    print('等 %.0f s ...' % wait)
    time.sleep(wait)

cmd = [sys.executable, str(ROOT / 'tools/cannjudge.py'), 'submit', '--problem',
       '6af1ca066bd0f9be379a6c84', '--dir', str(PKG), '--wait', '900']
print('发射时刻', time.strftime('%Y-%m-%d %H:%M:%S'))
rr = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding='utf-8', errors='replace')
print(rr.stdout[-4000:])
print('[rc=%d]' % rr.returncode)
if rr.returncode != 0:
    print('[stderr]', (rr.stderr or '')[-1500:])
