# -*- coding: utf-8 -*-
"""v379 变异非空证明：把**真会算错**的一行改掉，`_suite_vec` 必须转红。

⛔ 无效变异（本项目已经踩过一次）：把门控改 false（`DD == 2` → false、`nvu >= 1024u` → false）
   会**回落到标量链**，而标量链正是 A 列口径 ⇒ A==B 全绿 ⇒ 证明是空的。
   ⇒ 变异必须打在**快路的语义**上，不能打在"走不走快路"上。

三个候选（各有针对性，`argv[1]` 选）：
  qlim  : 批宽上限退化成常量 16（= 修复前的原状）⇒ 槽 lane 越过 `ixs` 的 `min(NB,n)` 截断 ⇒ 真命中被压成 0
  guard : 删掉 pad lane 的 `ofs` 精确过滤 ⇒ 假命中被当成真命中写回
  slot  : 槽步长 512 → 516 B ⇒ 目的偏移不再对齐到本槽起点（偏 1 个 float）

用法： python -B build\_v379_mut.py qlim   （然后 python -B build\_suite_vec.py v379-mut）
"""
import io
import os
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v379-c3pack')
DST = os.path.join(ROOT, 'ops', 'radius', 'v379-mut')
KIND = sys.argv[1] if len(sys.argv) > 1 else 'qlim'

MUTS = {
    'qlim': [
        ('const uint32_t qlim = (nvu >= (uint32_t)NB) ? 16u : (uint32_t)(nvu >> 7);',
         'const uint32_t qlim = 16u;'),
    ],
    'guard': [
        ('if ((fi2 - ((int64_t)fsg << 7)) >= fof) { continue; }',
         'if (fof == (int64_t)-1) { continue; }'),
    ],
    'slot': [
        ('oPX0 + (S) * 512u', 'oPX0 + (S) * 516u'),
    ],
}

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
for doc in ('NOTES.md', 'README.md'):
    p = os.path.join(DST, doc)
    if os.path.exists(p):
        os.remove(p)

P = os.path.join(DST, 'op_kernel', 'radius.cpp')
t = io.open(P, encoding='utf-8', newline='').read()
for needle, mut in MUTS[KIND]:
    n = t.count(needle)
    assert n == 1, ('%s: 锚点命中 %d 次（应为 1）' % (KIND, n))
    t = t.replace(needle, mut)
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('变异已写入 ops/radius/v379-mut  kind=%s' % KIND)
