# -*- coding: utf-8 -*-
"""v2457-bd8 提交前体检：换行 / BOM / 控制字符 / 替换符 / 体积 / workspace。

AGENTS §7-1b、§7-1c：Windows 上生成文本最常踩的三样（CRLF、反引号被转义、BOM）。
不看内容语义，只看字节。
"""
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
FILES = [
    'ops/radius/v2457-bd8/op_kernel/radius.cpp',
    'ops/radius/v2457-bd8/op_kernel/radius_tiling.h',
    'ops/radius/v2457-bd8/op_kernel/tiling_key_radius.h',
    'ops/radius/v2457-bd8/op_host/radius.cpp',
    'ops/radius/v2457-bd8/NOTES.md',
]
bad = 0
for rel in FILES:
    p = os.path.join(ROOT, rel.replace('/', os.sep))
    b = open(p, 'rb').read()
    crlf = b.count(b'\r\n')
    cr = b.count(b'\r') - crlf
    bom = 1 if b.startswith(b'\xef\xbb\xbf') else 0
    t = b.decode('utf-8', errors='strict')
    fffd = t.count('\ufffd')
    ctrl = [(i, hex(ord(c))) for i, c in enumerate(t) if ord(c) < 0x20 and c not in '\n\t']
    nbytes = len(b)
    flag = (crlf == 0 and cr == 0 and bom == 0 and fffd == 0 and not ctrl and nbytes < 390000)
    if not flag:
        bad += 1
    print('%-46s %8d B  CRLF=%-4d 裸CR=%-3d BOM=%d FFFD=%d ctrl=%-2d  %s'
          % (rel.split('v2457-bd8/')[-1], nbytes, crlf, cr, bom, fffd, len(ctrl),
             'OK' if flag else '!! FAIL %s' % ctrl[:4]))
    if ctrl:
        for i, h in ctrl[:5]:
            print('      ctrl@%d %s  ctx=%r' % (i, h, t[max(0, i - 30):i + 30]))

# 4 个提交文件合计体积（平台上限 390 KB 是**单文件**硬门，这里两个都报）
sub = [f for f in FILES if not f.endswith('NOTES.md')]
tot = sum(os.path.getsize(os.path.join(ROOT, f.replace('/', os.sep))) for f in sub)
print('-' * 100)
print('4 个提交文件合计 %d B（单文件上限 390 000 B）' % tot)

# workspace = 0
host = io.open(os.path.join(ROOT, 'ops', 'radius', 'v2457-bd8', 'op_host', 'radius.cpp'),
               encoding='utf-8').read()
ws = host.count('currentWorkspace[0] = 0')
print('workspace 归零行：%d 处  %s' % (ws, 'OK' if ws == 1 else '!! 查'))
# 禁用 API
for tok in ('PRINTF', 'getenv'):
    n = host.count(tok)
    print('host 里 %-8s : %d  %s' % (tok, n, 'OK' if n == 0 else '!! 违禁'))

print('-' * 100)
print('RESULT: %s' % ('PASS' if bad == 0 and ws == 1 else 'FAIL'))
sys.exit(0 if bad == 0 and ws == 1 else 1)
