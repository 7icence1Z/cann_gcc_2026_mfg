# -*- coding: utf-8 -*-
"""第 21 炮：v245-strictlt。间距 >=10min + 4 文件 md5 + submit + 结果表。"""
import hashlib
import io
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')
PKG = ROOT / 'ops/radius/v245-strictlt'
PID = '6af1ca066bd0f9be379a6c84'
MIN_GAP_S = 630  # 10.5 min（10 min 下限 + 30 s 余量）

UPLOAD = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
          'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']


def md5(p):
    return hashlib.md5(Path(p).read_bytes()).hexdigest().upper()


# ---- 上次提交时间：取 shotlog.tsv 最后一行的时刻 ----
lines = [ln for ln in io.open(ROOT / 'build/shotlog.tsv', encoding='utf-8', newline='')
         .read().replace('\r\n', '\n').split('\n') if ln.strip()]
last = lines[-1].split('\t')
last_t = datetime.strptime(last[0].strip(), '%Y-%m-%d %H:%M:%S')
now = datetime.now()
gap = (now - last_t).total_seconds()
print('上次 %s（%s）→ 现在 %s，间隔 %.1f min' % (last[0].strip(), last[1], now.strftime('%H:%M:%S'), gap / 60.0))
if gap < MIN_GAP_S:
    wait = MIN_GAP_S - gap + 5
    print('等 %.0f s 再发' % wait)
    time.sleep(wait)

print('== 4 个上传文件 ==')
for f in UPLOAD:
    p = PKG / f
    print('   %-30s %7d B  %s  crlf=%d' % (f, p.stat().st_size, md5(p),
                                           p.read_bytes().count(b'\r\n')))

cmd = [sys.executable, str(ROOT / 'tools/cannjudge.py'), 'submit',
       '--problem', PID, '--dir', str(PKG), '--wait', '900']
print('[submit]', ' '.join(cmd[1:]))
r = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding='utf-8', errors='replace')
print(r.stdout)
if r.returncode != 0:
    print('[stderr]', (r.stderr or '')[-3000:])
print('[%s] fire 结束 rc=%d' % (time.strftime('%H:%M:%S'), r.returncode))
