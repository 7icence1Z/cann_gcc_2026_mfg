# -*- coding: utf-8 -*-
import hashlib, io, os

PKG = r'ops\radius\v2563-dd2tab'
FILES = ['op_kernel\\radius.cpp', 'op_host\\radius.cpp', 'op_kernel\\radius_tiling.h',
         'op_kernel\\tiling_key_radius.h', 'NOTES.md']
EXP = {'op_kernel\\radius.cpp': ('4E90E5C9A4B6AF032A6493B93B0ECCAD', 363466),
       'op_host\\radius.cpp': ('21569BC4683130A01ABC67E4D91D69F1', 24610)}

tot = 0
for f in FILES:
    p = os.path.join(PKG, f)
    b = open(p, 'rb').read()
    t = io.open(p, encoding='utf-8', newline='').read()
    ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
    h = hashlib.md5(b).hexdigest().upper()
    if f in EXP:
        tot += len(b)
        ok = 'OK' if (h, len(b)) == EXP[f] else '*** MISMATCH ***'
    else:
        ok = '-'
    print('%-26s %7d B  md5=%s  CRLF=%d FFFD=%d ctrl=%d lines=%d  %s' % (
        f, len(b), h, b.count(b'\r\n'), t.count('\ufffd'), len(ctrl), t.count('\n') + 1, ok))
print('四文件合计 = %d B ; 硬上限 399360 ; 余 %d B' % (tot, 399360 - tot))

# 与 pristine 备份逐字节比对（突变自证的还原核对）
for src, bak in [('op_kernel\\radius.cpp', 'op_kernel_radius.cpp'), ('op_host\\radius.cpp', 'op_host_radius.cpp')]:
    a = open(os.path.join(PKG, src), 'rb').read()
    c = open(os.path.join(r'build\dd2tab\pristine', bak), 'rb').read()
    print('restore-check %-24s identical=%s' % (src, a == c))

# NOTES 结构自检：8 个必答项
note = io.open(os.path.join(PKG, 'NOTES.md'), encoding='utf-8', newline='').read()
for key in ['## 1. 血统', '### 四文件', '## 2. `DD == 2` 三段造表', '## 3. 本包到底做了什么',
            '## 4. 三门', '## 5. 突变自证', '## 6. Δ 预测', '## 7. 预登记判据', '## 8. 反证条件']:
    print('  section %-30s %s' % (key, 'FOUND' if key in note else '*** MISSING ***'))
print('NOTES 提及 DD == 2 无类比冗余:', 'DD == 2` 无类比冗余' in note or '无类比冗余' in note)
print('NOTES 提及 本机零覆盖:', '本机零覆盖' in note)
