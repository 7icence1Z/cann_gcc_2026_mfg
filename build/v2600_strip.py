# -*- coding: utf-8 -*-
"""v2600-c6cells: strip pure comment lines until 4-file total < 386000 B.

Rules (same as the v2597 precedent, semantics untouched):
  * only whole-line comments (`strip()` starts with `//`);
  * keep any line containing `v2600` (this package's mechanism notes) and `// =====`;
  * keep lines ending with backslash (continuation safety);
  * LF only, no BOM, no trailing blank line.
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2600-c6cells')
FILES = ['op_kernel/radius.cpp', 'op_host/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
LIMIT = 386000
TARGET = 383000
core = os.path.join(PKG, 'op_kernel/radius.cpp')
lines = io.open(core, encoding='utf-8', newline='').read().split('\n')
assert not any('\\' in l for l in lines if l.strip().startswith('//'))


def norm_len(s):
    return len(s.encode('utf-8')) + 1


PROT = set()
for _i, _s in enumerate(lines):
    if 'v2600' in _s:
        for _j in range(max(0, _i - 4), min(len(lines), _i + 5)):
            PROT.add(_j)


def is_cand(i):
    s = lines[i]
    if i in PROT:
        return False
    st = s.strip()
    if not st.startswith('//'):
        return False
    if 'v2600' in st or '=====' in st:
        return False
    if st.endswith('\\'):
        return False
    return True


sizes = {f: os.path.getsize(os.path.join(PKG, f)) for f in FILES}
total = sum(sizes.values())
need = total - TARGET
print('current 4-file total %d B (limit %d, need to cut %d B)' % (total, LIMIT, need))
for f in FILES:
    print('  %-28s %7d B' % (f, sizes[f]))

idx = [i for i in range(len(lines)) if is_cand(i)]
idx.sort(key=lambda i: -norm_len(lines[i]))
print('comment-line candidates %d lines / %d B'
      % (len(idx), sum(norm_len(lines[i]) for i in idx)))

cut, picked = 0, []
for i in idx:
    if cut >= need:
        break
    picked.append(i)
    cut += norm_len(lines[i])
print('drop %d lines / %d B -> total %d B' % (len(picked), cut, total - cut))

if '--apply' not in sys.argv:
    print('dry run (add --apply to write)')
    sys.exit(0)

drop = set(picked)
out = [l for i, l in enumerate(lines) if i not in drop]
assert '\n'.join(out).count('\r') == 0
io.open(core, 'w', encoding='utf-8', newline='').write('\n'.join(out))
sizes2 = {f: os.path.getsize(os.path.join(PKG, f)) for f in FILES}
total2 = sum(sizes2.values())
print('written: %d -> %d B (%d -> %d lines)'
      % (total, total2, len(lines), len(out)))
for f in FILES:
    print('  %-28s %7d B' % (f, sizes2[f]))
print('RESULT: %s (total %d B, limit %d)'
      % ('OK' if total2 < LIMIT else 'OVER', total2, LIMIT))
