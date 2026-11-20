# -*- coding: utf-8 -*-
"""Run the v220 pre_submit gate and save its exact stdout as UTF-8/LF.

Why a wrapper: this Windows console is cp936, so `subprocess` children write
GBK bytes while tools/pre_submit.py decodes them as UTF-8 (errors='replace').
That mangles the `实现语义 = ...` and `519 用例, 64 处不一致` lines and makes
the gate mis-report.  PYTHONIOENCODING=utf-8 on the child fixes it; this
wrapper also persists the bytes so NOTES §4 can quote them verbatim.
"""
import io
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
env = dict(os.environ)
env['PYTHONIOENCODING'] = 'utf-8'
env['PYTHONUTF8'] = '1'
cmd = [sys.executable, 'tools/pre_submit.py',
       'ops/radius/v220-fulllocal', '--base', 'ops/radius/v115-suffixlocal']
p = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True,
                   encoding='utf-8', errors='replace')
out = (p.stdout or '') + (p.stderr or '')
log = os.path.join(ROOT, 'build', '_v220_gate.log')
with io.open(log, 'w', encoding='utf-8', newline='\n') as f:
    f.write(out)
print('rc=%d  log=%s  chars=%d' % (p.returncode, log, len(out)))
try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass
print(out)
