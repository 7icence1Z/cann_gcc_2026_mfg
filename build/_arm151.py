# -*- coding: utf-8 -*-
"""第 151 炮武装：睡到 06:25:20（= 第 150 炮 05:55:01 + 30 min 节奏下限 + 余量），验 md5，再提交。

只在以下情形发：第 150 炮（`v350-noprobe1`，sid 6aff703585ad43bbe041940b）**仍读 `Runtime Error` / 507035**。
该前提已成立（05:55:01 实测），故武装。
包 = `v351-gm-inplace`（`GatherMask` 改 in-place，与官方同题 kernel L152/L157 及 v344 逐字同形）。
"""
import hashlib, io, os, subprocess, sys, time, datetime
sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\cann_gcc_2026_mfg'
NAME = 'v351-gm-inplace'
PKG = os.path.join(ROOT, 'ops', 'radius', NAME)
KERN = os.path.join(PKG, 'op_kernel', 'radius.cpp')
WANT = '6283EF5E94E8243C7BFCCEDDBFE26E97'
TARGET = datetime.datetime(2026, 11, 20, 6, 25, 20)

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
                    '--problem', 'radius', '--dir', 'ops/radius/' + NAME, '--wait', '900'],
                   cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
print((p.stdout or '') + (p.stderr or ''), flush=True)
print('exit=%d' % p.returncode, flush=True)
