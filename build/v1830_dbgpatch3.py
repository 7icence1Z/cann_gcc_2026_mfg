# -*- coding: utf-8 -*-
# 临时：同一发里同时吐 kf[]（点侧桶号）与 Sid[]（压实数组），一个查询 2 个 kf + 2 个 Sid
import io
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = ROOT + r'\ops\radius\v1830-c6bin2\op_kernel\radius.cpp'
BAK = ROOT + r'\build\_bak_radius.cpp'

s = io.open(BAK, encoding='utf-8', newline='').read()
old = '''            const int64_t slot = qi * kk;'''
assert s.count(old) == 1
body = '''            best[0] = (int64_t)kf.GetValue((uint32_t)(2 * (int32_t)q));
            best[1] = (int64_t)kf.GetValue((uint32_t)(2 * (int32_t)q + 1));
            best[2] = (int64_t)(Sid.GetValue((uint32_t)(2 * (int32_t)q)) >> 2);
            best[3] = (int64_t)(Sid.GetValue((uint32_t)(2 * (int32_t)q + 1)) >> 2);
            nh = 4;
'''
s = s.replace(old, body + old, 1)
io.open(SRC, 'w', encoding='utf-8', newline='\n').write(s)
print('kf&sid dual dump installed')
