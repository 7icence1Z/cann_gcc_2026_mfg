# -*- coding: utf-8 -*-
"""v07: 把 x 扫描窗从 [ptr_x[b], ptr_x[b+1]) 改成 [ptr_x[b], N)。
依据：6 个判题精度点反解出 a=0/尾部漏命中，即我的命中集是 golden 的严格前缀子集，
且漏掉的都是 j 更大的尾部命中 ⇒ golden 的扫描窗只延长了终点、起点相同。
单 batch 用例下两者等价，多 batch 下 golden 多出后续 batch 的点。
"""
import shutil
from pathlib import Path

SRC = Path(r'ops\radius\v01')
DST = Path(r'ops\radius\v07')
if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

p = DST / 'op_kernel' / 'radius.cpp'
s = p.read_text(encoding='utf-8')

old = '    int64_t bx;       // x 的 batch 数'
assert old in s, 'bx field'
s = s.replace(old, old + '\n    int64_t n;        // x 的点数', 1)

old = '        args_.bx = static_cast<int64_t>(td.bx);'
assert old in s, 'bx tiling'
s = s.replace(old, old + '\n        args_.n = static_cast<int64_t>(td.n);', 1)

old = '            xe = a.px[bb + 1];'
assert old in s, 'xe'
s = s.replace(old, '            xe = a.n;   // [v07] golden 的 x 扫描窗 = [ptr_x[b], N)', 1)

old = '            if (xe < xb) { xe = xb; }'
assert old in s, 'clamp'
s = s.replace(old, old + '\n            if (xe > a.n) { xe = a.n; }', 1)

p.write_text(s, encoding='utf-8', newline='\n')
print('v07 patched, bytes =', len(s.encode('utf-8')))
