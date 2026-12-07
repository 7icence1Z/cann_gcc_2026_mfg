# -*- coding: utf-8 -*-
"""把 v2597-c3vec 的**整行注释**按长度从大到小删到 4 文件合计 < 386 000 B。

纪律：
  * 只删「整行都是注释」的行（`strip()` 以 `//` 开头），**代码一个字节不动**；
  * 保留所有含 `v2597` 的行（本包机制说明）与 `// =====` 段标题；
  * 保留以 `\` 结尾的行（宏续行，安全起见）；
  * 保留 `#if/#else/#endif` 等预处理行（不是注释行，天然不动）；
  * LF 结束、无 BOM、行尾不写空白。

usage:
    python -X utf8 -B build/_p_v2597_strip.py            # 干跑，只报告
    python -X utf8 -B build/_p_v2597_strip.py --apply    # 落盘
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2597-c3vec')
FILES = ['op_kernel/radius.cpp', 'op_host/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
LIMIT = 386000
TARGET = 383500          # 留 ≈2.5 KB 余量（后续若再加几行注释不至越线）

core = os.path.join(PKG, 'op_kernel/radius.cpp')
lines = io.open(core, encoding='utf-8', newline='').read().split('\n')
assert not any('\\' in l for l in lines if l.strip().startswith('//'))


def norm_len(s):
    """删掉这行能省多少字节（含换行）。"""
    return len(s.encode('utf-8')) + 1


PROT = set()
for _i, _s in enumerate(lines):
    if 'v2597' in _s:
        for _j in range(max(0, _i - 8), min(len(lines), _i + 9)):
            PROT.add(_j)


def is_cand(i):
    s = lines[i]
    if i in PROT:
        return False
    st = s.strip()
    if not st.startswith('//'):
        return False
    if 'v2597' in st or '=====' in st:
        return False
    if st.endswith('\\'):
        return False
    return True


sizes = {f: os.path.getsize(os.path.join(PKG, f)) for f in FILES}
total = sum(sizes.values())
need = total - TARGET
print('当前 4 文件合计 %d B（上限 %d，余量需砍 %d B）' % (total, LIMIT, need))
for f in FILES:
    print('  %-28s %7d B' % (f, sizes[f]))

idx = [i for i in range(len(lines)) if is_cand(i)]
idx.sort(key=lambda i: -norm_len(lines[i]))
print('整行注释候选 %d 行 / %d B' % (len(idx), sum(norm_len(lines[i]) for i in idx)))

cut, picked = 0, []
for i in idx:
    if cut >= need:
        break
    picked.append(i)
    cut += norm_len(lines[i])
print('将删 %d 行 / %d B ⇒ 合计 %d B' % (len(picked), cut, total - cut))

# 抽样看最长/最短各 5 条，确认删的是"废话"而不是机制说明
picked.sort()
for i in picked[:3]:
    print('  [%5d] %s' % (i + 1, lines[i][:100]))
print('  ...')
for i in picked[-3:]:
    print('  [%5d] %s' % (i + 1, lines[i][:100]))

if '--apply' not in sys.argv:
    print('干跑结束（加 --apply 落盘）')
    sys.exit(0)

drop = set(picked)
out = [l for i, l in enumerate(lines) if i not in drop]
assert '\n'.join(out).count('\r') == 0
io.open(core, 'w', encoding='utf-8', newline='').write('\n'.join(out))
sizes2 = {f: os.path.getsize(os.path.join(PKG, f)) for f in FILES}
total2 = sum(sizes2.values())
print('落盘：%d -> %d B（行数 %d -> %d）' % (total, total2, len(lines), len(out)))
for f in FILES:
    print('  %-28s %7d B' % (f, sizes2[f]))
print('RESULT: %s (合计 %d B, 上限 %d)' % ('OK' if total2 < LIMIT else 'OVER', total2, LIMIT))
