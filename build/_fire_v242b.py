# -*- coding: utf-8 -*-
"""第 19 炮（重做）：整包复制 v242 → v242b-nofix3（补齐 CMakeLists/README 等 S2 要求的文件），
退掉第三处修复，跑门禁（S6 已实测 PASS），再发。"""
import hashlib
import io
import os
import re
import shutil
import subprocess
import sys
import time

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v242-robust')
DST = os.path.join(ROOT, 'ops', 'radius', 'v242b-nofix3')
PROBLEM = '6af1ca066bd0f9be379a6c84'
FILES = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']
FIX3 = '''                xb = 0;
                xe = a.n;'''
NOFIX3 = '''                xb = 0;
                xe = 0;'''


def md5(p):
    with io.open(p, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest().upper()


def rd(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read().replace('\r\n', '\n')


def wr(p, s):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
print('copytree OK:', len(os.listdir(DST)), 'top-level entries')

K = os.path.join(DST, 'op_kernel/radius.cpp')
src = rd(K)
assert src.count(FIX3) == 2, src.count(FIX3)
wr(K, src.replace(FIX3, NOFIX3))
print('fix3 reverted (2 sites)')

sys.path.insert(0, os.path.join(ROOT, 'build'))
from _v230_lock import gate_lock  # noqa: E402

env = dict(os.environ, PYTHONIOENCODING='utf-8')
with gate_lock():
    p = subprocess.run([sys.executable, 'tools/pre_submit.py', 'ops/radius/v242b-nofix3',
                        '--base', 'ops/radius/v218-wrapscan'],
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8',
                       errors='replace', env=env)
out = (p.stdout or '') + (p.stderr or '')
wr(os.path.join(ROOT, 'build', '_v242b_gate.log'), out)
for line in out.splitlines():
    if line.startswith('  OK') or line.startswith('  FAIL') or line.startswith('RESULT'):
        print(line)
assert 'RESULT: PASS' in out, '门禁没过，停手'

for rel in FILES:
    print('   ', rel, md5(os.path.join(DST, rel)), os.path.getsize(os.path.join(DST, rel)))

log = rd(os.path.join(ROOT, 'build', 'shotlog.tsv'))
stamps = re.findall(r'^2026-11-18 (\d\d):(\d\d):(\d\d)', log, re.M)
last = max(stamps)
last_sec = int(last[0]) * 3600 + int(last[1]) * 60 + int(last[2])
now = time.localtime()
now_sec = now.tm_hour * 3600 + now.tm_min * 60 + now.tm_sec
print('上次 %02d:%02d:%02d → 现在 %02d:%02d:%02d，间隔 %.1f min' %
      (int(last[0]), int(last[1]), int(last[2]), now.tm_hour, now.tm_min, now.tm_sec,
       (now_sec - last_sec) / 60.0))
assert now_sec - last_sec >= 600

r = subprocess.run([sys.executable, 'tools/cannjudge.py', 'submit', '--problem', PROBLEM,
                    '--dir', 'ops/radius/v242b-nofix3', '--wait', '900'],
                   cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
print((r.stdout or '')[-4000:])
if r.returncode != 0:
    print('STDERR', (r.stderr or '')[-1500:])
sys.exit(r.returncode)
