# -*- coding: utf-8 -*-
"""发第 27 炮 v251-probe0local（单槽探针 + 局部号 row1）。带 10 min 间隔断言（读台账最后一行的时间戳算）。"""
import datetime
import io
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')
PKG = ROOT / 'ops/radius/v251-probe0local'
FLOOR = 630

rows = [l for l in io.open(ROOT / 'build/shotlog.tsv', encoding='utf-8', newline='').read()
        .replace('\r\n', '\n').split('\n') if l.strip() and not l.startswith('#')]
last = rows[-1].split('\t')[0]
t_last = datetime.datetime.strptime(last, '%Y-%m-%d %H:%M:%S').replace(
    tzinfo=datetime.timezone(datetime.timedelta(hours=8)))
sid_last = rows[-1].split('\t')[2]
now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8)))
gap = (now - t_last).total_seconds()
print('上一炮 %s（%s）距现在 %.0f s（下限 %d s）' % (last, sid_last, gap, FLOOR))
if gap < FLOOR + 15:
    wait = FLOOR + 15 - gap
    print('等 %.0f s ...' % wait)
    time.sleep(wait)

cmd = [sys.executable, str(ROOT / 'tools/cannjudge.py'), 'submit', '--problem',
       '6af1ca066bd0f9be379a6c84', '--dir', str(PKG), '--wait', '900']
t0 = time.strftime('%Y-%m-%d %H:%M:%S')
print('发射时刻（本机墙钟）', t0)
r = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding='utf-8', errors='replace')
print(r.stdout[-4000:])
print('[rc=%d]' % r.returncode)
if r.returncode != 0:
    print('[stderr]', (r.stderr or '')[-2000:])
