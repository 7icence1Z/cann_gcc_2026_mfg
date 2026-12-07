# -*- coding: utf-8 -*-
"""[us4_break5] 提交面体检：4 文件字节数 / 合计 / CRLF / md5 / AICore 禁用强转 / 控制字符。

判据（AGENTS §3 ①③、§4 第 7 条、§7 第 1b）：
  * 只 4 个文件：`*_tiling.h` / `tiling_key_*.h` / `op_host/*.cpp` / `op_kernel/*.cpp`
  * 合计 < 390 KB（平台硬线）、目标 < 385 KB（本任务口径）⇒ 这里同时报 380 KiB 的余量
  * `\\r\\n` == 0（纯 LF；Windows 上生成必须 newline='\\n'）
  * 无 `(float)(<无符号表达式>)`（判题机 AICore 编译期报错）
  * 无控制字符（除 \\n \\t）
用法: python -X utf8 -B build/us4_break5/pkg_stat.py <包名> [<父包名>]
"""
import hashlib
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2033-us4-break5'
PAR = sys.argv[2] if len(sys.argv) > 2 else ''
D = os.path.join(ROOT, 'ops', 'radius', PKG)

FILES = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']

UNSIGNED = r'(?:u?int(?:8|16|32|64)_t|unsigned|size_t|uint)'
# 真违禁形态 = `(float)` 紧接 `(` 且括号内出现**无符号量**（类型名/变量名/字面量后缀 u）
BADCAST = re.compile(r'\(\s*float\s*\)\s*\(\s*[^()]{0,40}?' + UNSIGNED)

tot = 0
print('== %s ==' % PKG)
for rel in FILES:
    p = os.path.join(D, rel.replace('/', os.sep))
    b = open(p, 'rb').read()
    tot += len(b)
    txt = b.decode('utf-8')
    crlf = b.count(b'\r\n')
    ctrl = sorted({hex(ord(c)) for c in txt if ord(c) < 0x20 and c not in '\n\t'})
    bad = []
    for m in BADCAST.finditer(txt):
        # 只报真正的"无符号表达式直接进 float"：跳过 (float)(int32_t) / (float)(int64_t) / (float)L 常量
        s = txt[m.start():m.start() + 60]
        if re.match(r'\(\s*float\s*\)\s*\(\s*(?:int|float|double|char)\w*', s):
            continue
        bad.append(s.split('\n')[0])
    print('  %-30s %8d B  %s  crlf=%d ctrl=%s badcast=%d'
          % (rel, len(b), hashlib.md5(b).hexdigest(), crlf, ctrl or '-', len(bad)))
    for x in bad[:4]:
        print('      !! %s' % x)
print('  %-30s %8d B = %.1f KB = %.1f%% of 390KB'
      % ('合计', tot, tot / 1024.0, 100.0 * tot / (390 * 1024)))
print('  余量: 390KB 线 %+d B / 385KB 目标 %+d B / 380KiB(389120) %+d B'
      % (390 * 1024 - tot, 385 * 1000 - tot, 389120 - tot))
if PAR:
    P = os.path.join(ROOT, 'ops', 'radius', PAR)
    print('== 与父包 %s 逐文件 ==' % PAR)
    for rel in FILES:
        a = open(os.path.join(P, rel.replace('/', os.sep)), 'rb').read()
        b = open(os.path.join(D, rel.replace('/', os.sep)), 'rb').read()
        print('  %-30s %s  Δ%+d B' % (rel, 'SAME' if a == b else 'DIFF', len(b) - len(a)))
