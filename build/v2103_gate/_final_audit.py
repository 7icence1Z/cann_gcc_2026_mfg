# -*- coding: utf-8 -*-
"""v2103 最终体检：4 文件 md5/字节、CRLF、diff 行数、红线、workspace。"""
import hashlib
import io
import os
import re

PKG = 'ops/radius/v2103-c6-csr-k8plus'
PAR = 'ops/radius/v2098-us4-break6'
FILES = ['op_kernel/radius.cpp', 'op_host/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']

tot = 0
for f in FILES:
    p = os.path.join(PKG, f)
    b = open(p, 'rb').read()
    tot += len(b)
    md5 = hashlib.md5(b).hexdigest()
    crlf = b.count(b'\r\n')
    par = os.path.join(PAR, f)
    same = ''
    if os.path.exists(par):
        pb = open(par, 'rb').read()
        same = '  [= 父包]' if pb == b else '  [!= 父包]'
        if pb != b:
            la = b.decode('utf-8', 'replace').split('\n')
            lb = pb.decode('utf-8', 'replace').split('\n')
            import difflib
            add = dele = 0
            for ln in difflib.unified_diff(lb, la, lineterm='', n=0):
                if ln.startswith('+') and not ln.startswith('+++'):
                    add += 1
                elif ln.startswith('-') and not ln.startswith('---'):
                    dele += 1
            same += '  +%d/-%d 行' % (add, dele)
    print('%-32s %8d B  md5 %s  CRLF=%d%s' % (f, len(b), md5, crlf, same))
print('4 文件合计 %d B = %.1f KB' % (tot, tot / 1024.0))

k = io.open(os.path.join(PKG, 'op_kernel/radius.cpp'), encoding='utf-8').read()
print('\n红线：')
print('  (float)(<无符号>)  :', len(re.findall(r'\(float\)\s*\(\s*[a-zA-Z_][\w\[\].()]*\s*[)?]', k)),
      '（粗扫，需人眼确认）')
print('  Muls<int32        :', k.count('Muls<int32'))
print('  Duplicate<int64_t>:', k.count('Duplicate<int64_t>'))
print('  PRINTF/getenv     :', k.count('PRINTF'), k.count('getenv'))
print('  syncAll() 道数    :', k.count('syncAll();'))
print('  kW 形状门         :', 'a.k >= 5 && a.k <= 31' in k)
print('  workspace(host)   :', re.findall(r'GetWorkspaceSizes\([^)]*\)\[0\]\s*=\s*\w+', io.open(os.path.join(PKG, 'op_host/radius.cpp'), encoding='utf-8').read()))
