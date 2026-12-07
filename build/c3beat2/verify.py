# -*- coding: utf-8 -*-
"""v2583-c3beat 体积/字面自检 + 与 v2571-yub 的统一差分（只读，不写）。"""
import difflib
import hashlib
import io
import os

NEW = 'ops/radius/v2583-c3beat/op_kernel/radius.cpp'
OLD = 'ops/radius/v2571-yub/op_kernel/radius.cpp'

FOUR = ['op_host/radius.cpp', 'op_kernel/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']


def head(p, root):
    b = io.open(os.path.join(root, p), 'rb').read()
    t = b.decode('utf-8')
    assert '\ufffd' not in t, p
    print('  %-30s bytes=%-7d lines=%-5d md5=%s' % (p, len(b), t.count('\n') + (0 if t.endswith('\n') else 1),
                                                    hashlib.md5(b).hexdigest()))
    return len(b), t


tot = 0
print('== v2583-c3beat 四个上传文件 ==')
for p in FOUR:
    n, t = head(p, 'ops/radius/v2583-c3beat')
    tot += n
    assert '\r' not in t, p + ' 含 CR'
    ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
    assert not ctrl, p + ' 含控制字符'
print('  TOTAL=%d  CAP=399360  MARGIN=%d' % (tot, 399360 - tot))

nt = io.open(NEW, encoding='utf-8', newline='').read()
ot = io.open(OLD, encoding='utf-8', newline='').read()
print('  括号: new {%d} vs }{%d}   old {%d} vs }{%d}' % (nt.count('{'), nt.count('}'), ot.count('{'), ot.count('}')))

d = list(difflib.unified_diff(ot.split('\n'), nt.split('\n'), 'v2571-yub', 'v2583-c3beat', n=2, lineterm=''))
print('\n== 统一差分（%d 行） ==' % len(d))
for ln in d:
    print(ln)
