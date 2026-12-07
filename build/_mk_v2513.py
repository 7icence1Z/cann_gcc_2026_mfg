import hashlib
import os
import re
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2474-t4tab')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2513-t0tval')

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST, ignore=shutil.ignore_patterns('.git', '__pycache__'))

KP = os.path.join(DST, 'op_kernel', 'radius.cpp')
raw = open(KP, 'rb').read().decode('utf-8')
lines = raw.replace('\r\n', '\n').split('\n')
print('kernel lines', len(lines))

# 找 tiling 取数段的结尾：最后一个 tvXxx = ...GetValue 之后的收尾大括号
last = None
for i, l in enumerate(lines):
    if 'tvQblk = tilUb.GetValue(' in l:
        last = i
print('tvQblk read  L%d : %s' % (last + 1, lines[last].strip()))
assert last is not None

# 往后找第一处仅为 '    }' 的行（tiling 作用域结束）
close = None
for j in range(last + 1, last + 6):
    if lines[j].strip() == '}':
        close = j
        break
print('scope close  L%d : %r' % (close + 1, lines[close]))
assert close is not None

ins = [
    '    //   ===== [v2513 - T0TVAL] 仪器：做完 tiling 取数就返回 =====',
    '    //   与 v2511（3.860，什么都不做）相减 ⇒ 48 B DataCopyPad + MTE2_S 等待 + 12 次 GetValue 的价。',
    '    //   与 v2503（5.403，薄路径入口）相减 ⇒ 快路闸 + bn/bid + qa + 派发的价。',
    '    //   12 个字段全部 XOR 进 chk ⇒ 编译器不许 DCE 掉任何一次 GetValue。',
    '    {',
    '        uint32_t chk = tvN ^ tvM ^ tvD ^ tvK ^ tvBx ^ tvBy',
    '                     ^ tvFp16 ^ tvIgn ^ tvSpin ^ tvQblk',
    '                     ^ (uint32_t)tvR2 ^ (uint32_t)tvR;',
    '        if (chk != 0xFFFFFFFFu) { return; }',
    '    }',
]
lines[close + 1:close + 1] = ins

out = '\n'.join(lines)
open(KP, 'wb').write(out.encode('utf-8'))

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

L2 = t.split('\n')
for i in range(last - 1, close + 12):
    print('%5d | %s' % (i + 1, L2[i][:150]))

tot = sum(os.path.getsize(os.path.join(r_, f)) for r_, _, fs in os.walk(DST) for f in fs)
print('package total %d B' % tot)
