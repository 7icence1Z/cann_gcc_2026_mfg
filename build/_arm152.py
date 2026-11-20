# -*- coding: utf-8 -*-
"""第 152 炮武装：睡到 06:56:00（= 第 151 炮 06:25:20 + 30 min 节奏下限 + 余量），验 md5，再提交。

发的前提：第 151 炮（`v351-gm-inplace`）**仍读 `Runtime Error` / 507035** —— 06:25:20 实测成立。
包 = `v354-al256`：UB 槽位起点 64 B → **256 B** 对齐。唯一变量。
依据：官方同题 kernel `kernels__op_kernel__radius.cpp` L15
`constexpr uint32_t ALIGN_NUM_64 = 64; // CompareScalar function requires 256B alignment.`
"""
import hashlib, io, os, subprocess, sys, time, datetime
sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\cann_gcc_2026_mfg'
NAME = 'v354-al256'
PKG = os.path.join(ROOT, 'ops', 'radius', NAME)
KERN = os.path.join(PKG, 'op_kernel', 'radius.cpp')
WANT = '60D1DEB7CB32604460963DD5776BFEAA'
TARGET = datetime.datetime(2026, 11, 20, 6, 56, 0)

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
