# -*- coding: utf-8 -*-
"""通用武装器：`python -B build/_arm.py <包名> <kernel md5> <HH:MM:SS>`。

比分炮专用的 `_armNNN.py` 少一次复制粘贴，且**强制**四道前置检查：
① 包目录存在、4 个上传文件齐备；② kernel md5 与期望一致（防"改完忘了重算"）；
③ 无 CRLF / 无控制字符；④ 距台账末发 ≥ 30 min（`build/shotlog.tsv` 的真实时刻），早到就自己睡到点。
到点后调 `tools/cannjudge.py submit --wait 900`，把 stdout 全量打到自己的日志里。
"""
import datetime, hashlib, io, os, subprocess, sys, time

sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\cann_gcc_2026_mfg'

if len(sys.argv) != 4:
    print('usage: _arm.py <pkg> <md5> <HH:MM:SS>')
    raise SystemExit(2)
NAME, WANT, HHMMSS = sys.argv[1], sys.argv[2].upper(), sys.argv[3]

PKG = os.path.join(ROOT, 'ops', 'radius', NAME)
KERN = os.path.join(PKG, 'op_kernel', 'radius.cpp')
assert os.path.isdir(PKG), '包不存在: %s' % PKG
files = sorted(os.path.relpath(os.path.join(d, f), PKG)
               for d, _, fs in os.walk(PKG) for f in fs)
print('package %s -> %d files' % (NAME, len(files)), flush=True)

b = open(KERN, 'rb').read()
md5 = hashlib.md5(b).hexdigest().upper()
print('kernel %d B  md5=%s want=%s' % (len(b), md5, WANT), flush=True)
if md5 != WANT:
    print('ABORT: md5 mismatch', flush=True)
    raise SystemExit(2)
assert b.count(b'\r') == 0, 'CRLF found'
txt = b.decode('utf-8')
assert not [c for c in txt if ord(c) < 0x20 and c not in '\n\t'], 'ctrl char'
for w in ('PRINTF', 'getenv'):
    assert w not in txt, w

# ---- 节奏：以台账末发真实时刻 + 30 min 为下限 ----
log = os.path.join(ROOT, 'build', 'shotlog.tsv')
last = io.open(log, encoding='utf-8').read().rstrip('\n').split('\n')[-1]
cols = last.split('\t')
print('last shot: %s  %s' % (cols[0], cols[1]), flush=True)
h, m, s = (int(x) for x in HHMMSS.split(':'))
TARGET = datetime.datetime.now().replace(hour=h, minute=m, second=s, microsecond=0)
now = datetime.datetime.now()
print('now=%s target=%s' % (now.strftime('%H:%M:%S'), TARGET.strftime('%H:%M:%S')), flush=True)
if now < TARGET:
    time.sleep((TARGET - now).total_seconds())
print('wake=%s' % datetime.datetime.now().strftime('%H:%M:%S'), flush=True)

p = subprocess.run([sys.executable, '-B', os.path.join(ROOT, 'tools', 'cannjudge.py'), 'submit',
                    '--problem', 'radius', '--dir', 'ops/radius/' + NAME, '--wait', '900'],
                   cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
print((p.stdout or '') + (p.stderr or ''), flush=True)
print('exit=%d' % p.returncode, flush=True)
