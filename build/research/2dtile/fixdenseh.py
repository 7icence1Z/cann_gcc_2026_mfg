# -*- coding: utf-8 -*-
"""抢救 denseH.py：PowerShell `Get-Content -Raw` 按 GBK 解码了 UTF-8 中文注释（AGENTS §7.1 的坑），
写回后整个中文段变成乱码、并且第 60/61 行之间的换行丢了。

本脚本做**可逆复原**：当前文本 → cp936 编码 → utf-8 解码 = 原文（UTF-8 中文按 GBK 读出来是合法 GBK 串）。
失败则报错退出，不写文件。
"""
import hashlib
import io
import sys

P = 'build/research/2dtile/denseH.py'

s = io.open(P, encoding='utf-8', newline='').read()
print('current: %d chars, U+FFFD = %d, crlf = %d'
      % (len(s), s.count('\ufffd'), s.count('\r\n')))
if '\ufffd' in s:
    print('!! 有替换字符，不可逆')
    sys.exit(1)
try:
    orig = s.encode('cp936').decode('utf-8')
except Exception as e:                     # noqa: BLE001
    print('!! 不可逆: %r' % (e,))
    sys.exit(1)

print('reversed: %d chars, crlf = %d, md5(u8) = %s'
      % (len(orig), orig.count('\r\n'),
         hashlib.md5(orig.encode('utf-8')).hexdigest().upper()))

# 合并行：第 60–61 行原本是两条（注释 + subprocess.run）
BAD = '同口径。    p = subprocess.run([A.GXX'
if BAD in orig:
    orig = orig.replace(BAD, '同口径。\n    p = subprocess.run([A.GXX')
    print('  fixed merged line (comment / p = subprocess.run)')
else:
    print('  no merged line found (BAD 字符串不在)')
for k in ('import io', 'def compose', '_tu_%s.cpp', 'DENSEH' ):
    print('  %-14s %d' % (k, orig.count(k)))
if 'def compose' not in orig or 'import io' not in orig:
    print('!! 复原结果缺关键符号，中止')
    sys.exit(1)
orig = orig.replace('\r\n', '\n')
with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(orig)
print('written: %d B, crlf %d'
      % (len(orig.encode('utf-8')), orig.count('\r\n')))
