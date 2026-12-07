# -*- coding: utf-8 -*-
"""v2034 交付前自检：红线（4 文件总量 / CRLF / unsigned-float / 断言 / 探针）＋ NOTES 体检。"""
import hashlib
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2034-c4t8-c6sort')
UP = [os.path.join('op_kernel', 'radius.cpp'), os.path.join('op_host', 'radius.cpp'),
      os.path.join('op_kernel', 'radius_tiling.h'), os.path.join('op_kernel', 'tiling_key_radius.h')]
LIMIT = 394240
BAD = 0


def bad(msg):
    global BAD
    BAD += 1
    print('  ERR ' + msg)


tot = 0
for p in UP:
    b = open(os.path.join(PKG, p), 'rb').read()
    tot += len(b)
    print('  %-32s %7d B  md5 %s  CRLF %d' % (p, len(b), hashlib.md5(b).hexdigest(), b.count(b'\r\n')))
    if b'\r\n' in b:
        bad('%s 含 CRLF' % p)
print('  4 文件总量 %d B  (%.2f KB)  红线 %d B  余量 %d B' % (tot, tot / 1024.0, LIMIT, LIMIT - tot))
if tot > LIMIT:
    bad('4 文件总量越线')

k = io.open(os.path.join(PKG, 'op_kernel', 'radius.cpp'), encoding='utf-8', newline='').read()
uf = re.findall(r'\(float\)\s*\(\s*(?:unsigned[^)]*|u?int32_t\s*\)?\s*\w*\s*\*[^)]*)\)', k)
print('  unsigned->float 强转 %d 处' % len(uf))
if uf:
    bad('AICore 禁 unsigned→float')
for pat, want, why in [
        (r'static_assert\(184832 \+ 1024 \* 4 <= 192512', 1, '512 池 UB 断言'),
        (r'RadiusSort512\(u, ', 2, 'RadiusSort512 定义+调用'),
        (r'RadiusSort256', 0, 'RadiusSort256 已整段删除'),
        (r'Sort32\(u\.spA, sf, idx, 16\)', 1, 'Sort32 repeat 16'),
        (r'validBit|15u, 1\)', 3, '主 validBit=15（1 注释 + 2 调用点）'),
        (r'u\.msk\[mo\]', 2, 'CompareScalar+GatherMask 同片掩码'),
        (r'u\.ppx\[\(uint32_t\)al\], poison', 1, 'Policy Z：ppx 陈旧 lane 投毒'),
        (r'used <= 512', 1, '池门 512'),
        (r'RADIUS_PROBE', 2, '探针钩子（2 处）'),
]:
    n = len(re.findall(pat, k))
    print('  %-28s %d（期望 %d）' % (why, n, want))
    if n != want:
        bad('%s 命中 %d != %d' % (why, n, want))

raw = k.encode('utf-8')
print('  kernel %d B / %d LF / 控制字符 %d'
      % (len(raw), raw.count(b'\n'),
         len([c for c in k if ord(c) < 0x20 and c not in '\n\t'])))
if len([c for c in k if ord(c) < 0x20 and c not in '\n\t']):
    bad('kernel 含非法控制字符')

nb = open(os.path.join(PKG, 'NOTES.md'), 'rb').read()
nt = nb.decode('utf-8')
print('  NOTES.md %d B  CRLF %d  控制字符 %d'
      % (len(nb), nb.count(b'\r\n'), len([c for c in nt if ord(c) < 0x20 and c not in '\n\t'])))
if b'\r\n' in nb:
    bad('NOTES.md 含 CRLF')
if '未发' not in nt:
    bad('NOTES.md 缺 sid=未发')
for kk in ('[UNVERIFIED]', '预登记', 'UB'):
    if kk not in nt:
        bad('NOTES.md 缺 %s' % kk)

print('RESULT:', 'FAIL' if BAD else 'PASS（可发）')
sys.exit(1 if BAD else 0)
