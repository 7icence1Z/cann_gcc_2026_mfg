# -*- coding: utf-8 -*-
"""生成 ops/radius/v2356-b8probe —— µs 四格 cap → 8（纯 host，内核与 v2335 逐字节相同）。

目的只有一个：**把 `t0(B)` 在 B=8 上的判题机真值量出来。**
现在整个夜晚的赌注都压在一个没有直接测过的数上：`nq>16` 闸之外的小 B 从来没在判题机上跑过，
`t0(8)` 是拿 910B2 的 `0.76+0.104·B` 外推的。这一发把它换成真值。

唯一变量：`op_host/radius.cpp` 的 `if (!wide_axis) { ... }` 内，`bstar` 之后加一行 `cap → 8`。
- c1 B=19→8（nq 4→10）、c7 B=20→8（nq 4→10）、c2 B=14→8（nq 3→6）、c8 B=15→8（nq 3→6）
- c3/c4/c5/c6 全走 `wide_axis` 分支 ⇒ **blockDim 恒 40，逐字节不动**（c6 的 `m*k=304640 ≥ 65536` 保证进 wide）
- `nq ≤ 16` ⇒ 不碰 kernel L2340–2341 的闸；`bstar` 保留在后面会被 8 覆盖，故顺序：先 bstar 后 cap=8
"""
import hashlib
import io
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2335-us4-fma')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2356-b8probe')

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
print('[copy] v2335-us4-fma -> v2356-b8probe')

HP = os.path.join(DST, 'op_host', 'radius.cpp')
L = io.open(HP, encoding='utf-8', newline='').read().split('\n')

#   锚点：v2098 的 bstar 收尾 `}`，紧跟着 `// [v2121] 回滚 ...` 那一行注释
ANCH_RET = None
ANCH_COM = None
for i, s in enumerate(L):
    if ANCH_COM is None and s.strip().startswith('// [v2121] 回滚 v2115/v2119'):
        ANCH_COM = i
        ANCH_RET = i - 1
if ANCH_RET is None:
    sys.exit('找不到 [v2121] 回滚注释锚点')
assert L[ANCH_RET].strip() == '}', 'bstar 收尾不是裸 }：%r' % L[ANCH_RET]

NEW = [
    '            // ===== [v2356-b8probe · 本发唯一变量] µs 四格 cap → 8 =====',
    '            //   目的：把 `t0(B)` 在 `B=8` 上的**判题机真值**量出来。现在 `t0(8)` 是拿',
    '            //   910B2 的 `0.76 + 0.104·B` 外推的，而 `nq>16` 闸之外的 B 从来没在判题机上跑过。',
    '            //   覆盖：c1 19→8（nq 4→10）、c7 20→8（nq 4→10）、c2 14→8（nq 3→6）、c8 15→8（nq 3→6）；',
    '            //   ms 四格全走 `wide_axis` ⇒ blockDim 恒 40，逐字节不动。',
    '            //   `nq<=16` ⇒ 不碰 kernel L2340–2341 的闸。',
    '            if (cap > 8) { cap = 8; }',
]
L = L[:ANCH_RET + 1] + NEW + L[ANCH_RET + 1:]
io.open(HP, 'w', encoding='utf-8', newline='\n').write('\n'.join(L))
print('[patch] host L%d 后插入 %d 行（锚点 = [v2121] 回滚注释）' % (ANCH_RET + 1, len(NEW)))

for rel in ('op_kernel/radius.cpp', 'op_host/radius.cpp',
            'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
    p = os.path.join(DST, rel.replace('/', os.sep))
    b = io.open(p, 'rb').read()
    t = b.decode('utf-8')
    print('%-32s %7d  md5=%s  crlf=%d  bom=%s  fffd=%s  ctrl=%d' % (
        rel, len(b), hashlib.md5(b).hexdigest(), b.count(b'\r\n'),
        b[:3] == b'\xef\xbb\xbf', '\ufffd' in t,
        len([c for c in t if ord(c) < 0x20 and c not in '\n\t'])))

#   内核必须与 v2335 逐字节相同
a = io.open(os.path.join(SRC, 'op_kernel', 'radius.cpp'), 'rb').read()
b = io.open(os.path.join(DST, 'op_kernel', 'radius.cpp'), 'rb').read()
print('[check] kernel == v2335 : %s' % (a == b))
assert a == b, '内核被动了'
