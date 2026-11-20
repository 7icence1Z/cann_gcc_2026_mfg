# -*- coding: utf-8 -*-
"""v11 = v07 + 批号查找改成 numpy searchsorted(side='left') 语义。

证据链（v07/v08/v09/v10 四次提交，precision 全部 = 0.9972916666666667，分毫不差）：
  * v08 关 FMA、v09 fp16 逐运算舍入、v10 严格 <   ⇒ 三种“判据侧”改动都没动分毫
  ⇒ 残差不是舍入/贴边，而是**某一批 query 的配对集合真的不同**。
元素账（row0 恒等于 i，所以“某个槽位 j 不同”只算 1 个元素）：
     13 = 11 + 2  ⇒  一个 query 的命中表从第 0 槽起整体错位（11 个 j 不同）
                     + 1 个多出来的命中（-1 对命中，算 2）
  ⇒ 只有一个 query 的**窗口起点**和 golden 不同，它多扫到了前面一批的点。
最自然的成因：golden 用 np.searchsorted(ptr_y, i) - 1 找 query 的 batch，
  side 默认 'left' ⇒ i 正好等于某个批边界值时会落到**前一批**（我的实现落到本批）。
  这正好只在 i ∈ {ptr_y[b]} 的少数 query 上生效，且与精度完全无关。
本变体：把批号推进条件 py[b+1] <= i 改成 py[b+1] < i（初值二分类同），
  即 b = max(0, #{py < i} - 1)。ptr_y 无重复时，仅边界 query 的批号减 1。
"""
import shutil
from pathlib import Path

SRC = Path(r'ops\radius\v07')
DST = Path(r'ops\radius\v11')
if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

p = DST / 'op_kernel' / 'radius.cpp'
s = p.read_text(encoding='utf-8')

old_bin = """            const int64_t mid = (lo + hi + 1) >> 1;
            if (a.py[mid] <= a.q0) {"""
assert old_bin in s, 'binsearch'
new_bin = """            const int64_t mid = (lo + hi + 1) >> 1;
            if (a.py[mid] < a.q0) {   // [v11] 严格小于 = searchsorted(side='left') 语义"""
s = s.replace(old_bin, new_bin, 1)

old_adv = """        while ((b + 1) < a.by && a.py[b + 1] <= i) {"""
assert old_adv in s, 'advance'
new_adv = """        while ((b + 1) < a.by && a.py[b + 1] < i) {   // [v11] 同上：边界 query 归前一批"""
s = s.replace(old_adv, new_adv, 1)

p.write_text(s, encoding='utf-8', newline='\n')
print('v11 patched, bytes =', len(s.encode('utf-8')))
