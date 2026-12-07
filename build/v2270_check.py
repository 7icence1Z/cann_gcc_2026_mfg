# -*- coding: utf-8 -*-
"""v2270-c6-batch 交付体检：4 文件预算 / CRLF / workspace[0] / __aicore__ 完整 / 违禁串。"""
import io
import os

PKG = r'ops\radius\v2270-c6-batch'
PAR = r'ops\radius\v2265-c5-postS-ign'
FILES = [r'NOTES.md', r'op_host\radius.cpp', r'op_kernel\radius.cpp',
         r'op_kernel\radius_tiling.h', r'op_kernel\tiling_key_radius.h']
BAD = ['(float)(unsigned', 'Duplicate<int64_t>', 'Muls<int32_t>', 'PRINTF', 'getenv']
tot = 0
for f in FILES:
    p = os.path.join(PKG, f)
    b = open(p, 'rb').read()
    t = b.decode('utf-8')
    crlf = b.count(b'\r\n')
    tot += len(b)
    print('%-30s %8d B  CRLF=%d  lines=%d' % (f, len(b), crlf, t.count('\n')))
    for s in BAD:
        if s in t:
            print('   !! 违禁串: %s' % s)
print('TOTAL %d B  (预算 390000, 余 %d)' % (tot, 390000 - tot))
host = io.open(os.path.join(PKG, r'op_host\radius.cpp'), encoding='utf-8').read()
import re
m = re.search(r'GetWorkspaceSizes\(1\)\[0\]\s*=\s*([^;]+);', host)
print('workspace[0] =', m.group(1).strip() if m else '未找到')
k_new = io.open(os.path.join(PKG, r'op_kernel\radius.cpp'), encoding='utf-8').read()
k_old = io.open(os.path.join(PAR, r'op_kernel\radius.cpp'), encoding='utf-8').read()
print('__aicore__ : 新 %d / 父 %d' % (k_new.count('__aicore__'), k_old.count('__aicore__')))
print('pCN[ : 新 %d / 父 %d' % (k_new.count('pCN['), k_old.count('pCN[')))
print('kwCont 出现 %d 次' % k_new.count('kwCont'))
