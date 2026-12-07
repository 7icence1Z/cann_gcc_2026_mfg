# -*- coding: utf-8 -*-
"""派生 build/_suite_seg.py 的只读副本（不改原脚本，build/ 既有脚本冻结）。

改动三处（路径 + 变异锚点）：
  1) ROOT 由 HERE/.. 改成 HERE/../..（副本多下一层 build/v2027_clean/）；
  2) AB / OUTD 由 HERE/... 改成 ROOT/build/...（同上原因）；
  3) 变异锚点断言由 count==1 放宽成 count>=1（`ax.head = rb - ax.n0;` 在 fp32/fp16
     两条向量臂里各出现一次 ⇒ 原脚本的 mutant 表对 v2027 用不了）。

用途：跑 --mutant=m3，若 bx>1 的用例由 PASS 翻成 FAIL ⇒ 证明那一支**真的执行了**
`RadiusRunSegVec`（否则变异落在死码里，A/B 仍逐字节相同）。
"""
import io, os

src = os.path.join('build', '_suite_seg.py')
dst = os.path.join('build', 'v2027_clean', 'seg_mut.py')
s = io.open(src, encoding='utf-8').read()


def sub(old, new):
    global s
    assert s.count(old) == 1, (old, s.count(old))
    s = s.replace(old, new)


sub("ROOT = os.path.abspath(os.path.join(HERE, '..'))",
    "ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))")
sub("AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')",
    "AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')")
sub("OUTD = os.path.join(HERE, 'research', '2dtile', '_suite_seg')",
    "OUTD = os.path.join(ROOT, 'build', 'research', '2dtile', '_suite_seg')")
sub("assert core.count(old) == 1, ('", "assert core.count(old) >= 1, ('")

io.open(dst, 'w', encoding='utf-8', newline='\n').write(s)
print('wrote', dst)
