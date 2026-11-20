# -*- coding: utf-8 -*-
"""第 150 炮武装：睡到 05:55:00（= 第 148 炮 05:24:56 + 30 min 节奏下限），验 md5，再提交。"""
import hashlib, io, os, subprocess, sys, time, datetime
sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\cann_gcc_2026_mfg'
PKG = os.path.join(ROOT, 'ops', 'radius', 'v350-noprobe1')
KERN = os.path.join(PKG, 'op_kernel', 'radius.cpp')
WANT = '954F6F2C939638D261CB80CD76394A8D'
TARGET = datetime.datetime(2026, 11, 20, 5, 55, 0)

now = datetime.datetime.now()
print('now=%s target=%s' % (now.strftime('%H:%M:%S'), TARGET.strftime('%H:%M:%S')), flush=True)
if now < TARGET:
    time.sleep((TARGET - now).total_seconds())
print('wake=%s' % datetime.datetime.now().strftime('%H:%M:%S'), flush=True)

b = open(KERN, 'rb').read()
md5 = hashlib.md5(b).hexdigest().upper()
print('md5=%s want=%s' % (md5, WANT), flush=True)
if md5 != WANT:
    print('ABORT: kernel changed', flush=True)
    raise SystemExit(2)
assert b.count(b'\r') == 0, 'CRLF found'
assert not [c for c in b.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t'], 'ctrl char'

log = os.path.join(ROOT, 'build', 'shotlog.tsv')
print('--- last shotlog row ---\n' + io.open(log, encoding='utf-8').read().rstrip('\n').split('\n')[-1], flush=True)

p = subprocess.run([sys.executable, '-B', os.path.join(ROOT, 'tools', 'cannjudge.py'), 'submit',
                    '--problem', 'radius', '--dir', 'ops/radius/v350-noprobe1', '--wait', '900'],
                   cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
print((p.stdout or '') + (p.stderr or ''), flush=True)
print('exit=%d' % p.returncode, flush=True)
