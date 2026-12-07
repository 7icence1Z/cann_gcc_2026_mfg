import hashlib
import os
import re
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2474-t4tab')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2511-t0top')

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST, ignore=shutil.ignore_patterns('.git', '__pycache__'))

KP = os.path.join(DST, 'op_kernel', 'radius.cpp')
raw = open(KP, 'rb').read().decode('utf-8')
lines = raw.replace('\r\n', '\n').split('\n')
print('kernel lines', len(lines))

# --- 1) 找 radius() 的签名行与 (void)workspace; ---
sig = None
wk = None
for i, l in enumerate(lines):
    if sig is None and re.match(r'^__global__\s+__aicore__\s+void\s+radius\s*\(', l):
        sig = i
    if sig is not None and '(void)workspace;' in l and wk is None and i > sig:
        wk = i
print('signature  L%d' % (sig + 1))
print('workspace  L%d' % (wk + 1))
print('sig text   ', lines[sig][:100])
print('wk  text   ', lines[wk].strip()[:100])

assert sig is not None and wk is not None, 'entry not found'

# --- 2) 在 (void)workspace; 之后插入 return ---
ins = [
    '',
    '    //   ===== [v2511 - T0TOP] 仪器：入口第一件事就返回，量「平台 + 块启动」地板 =====',
    '    //   不发炮当候选。判题读数 = t_platform(B)。与 v2503（薄路径入口 5.403，同一血统）',
    '    //   相减 ⇒ tiling 取数（48 B DataCopyPad + 12 次 GetValue + MTE2_S 屏障）与快路闸的价。',
    '    return;',
]
lines[wk + 1:wk + 1] = ins

out = '\n'.join(lines)
open(KP, 'wb').write(out.encode('utf-8'))

# --- 3) 自检 ---
b = open(KP, 'rb').read()
t = b.decode('utf-8')
crlf = t.count('\r\n')
cr = t.count('\r') - crlf
ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
bad = t.count('\ufffd')
print('--- self-check ---')
print('bytes %d  lines %d' % (len(b), t.count('\n')))
print('crlf %d  bare-cr %d  ctrl %d  fffd %d' % (crlf, cr, len(ctrl), bad))
print('md5 %s' % hashlib.md5(b).hexdigest())
assert crlf == 0 and cr == 0 and len(ctrl) == 0 and bad == 0

# --- 4) 打印插入区 ---
L2 = t.split('\n')
for i in range(wk - 1, wk + 7):
    print('%5d | %s' % (i + 1, L2[i][:150]))

# --- 5) 其余文件 ---
for rel in ['op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']:
    p = os.path.join(DST, rel)
    if not os.path.exists(p):
        for root_, _, fs in os.walk(DST):
            for f in fs:
                if f == os.path.basename(rel):
                    p = os.path.join(root_, f)
    bb = open(p, 'rb').read()
    print('%-32s %7d B  md5 %s' % (os.path.basename(p), len(bb), hashlib.md5(bb).hexdigest()[:16]))

tot = sum(os.path.getsize(os.path.join(r_, f)) for r_, _, fs in os.walk(DST) for f in fs)
print('package total %d B' % tot)
