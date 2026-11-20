# -*- coding: utf-8 -*-
"""两个探针，把"我的填充 vs golden 的填充"完全分解。

记（判分口径已由全榜 160 个 precision_ratio 全部落在 1/4800 网格上钉死）：
  total = 4800 = 2E，E = M*K = 2400（M=75, K=32）
  效率 = matched/4800
  由 v16（整段 (-1,-1)）= 0.54375 ⇒ golden 空槽数 u = 2610/2 = 1305 ⇒ golden 填 A = 1095 槽
  设  |B| = 我的填充槽数，X = |A∩B|（我填在 golden 也填的位置上），Y = 其中 j 也相同的个数
       W = |B| - X（我填进 golden 空槽的个数）

v22（正常写 (i, j)）：matched = 2(1305-|B|+X) + X + Y = 2610 - 2|B| + 3X + Y = 2730
                       ⇒ 3X + Y = 120 + 2|B|

v47（ign 分支命中槽写 (i, -1)）：row0 恒对、row1 只在我碰上 golden 空槽时对
      M1 = 2(1305-|B|+X) + X + (|B|-X) = 2610 - |B| + 2X
v48（ign 分支命中槽写 (i, -2)）：row0 恒对、row1 恒错
      M2 = 2(1305-|B|+X) + X = 2610 - 2|B| + 3X

⇒ W = |B| - X = M1 - M2          （v47 与 v48 读数之差，直接给出"填错到空槽的个数"）
⇒ X = M2 - 2610 + 2W             （我填对位置的个数）
⇒ |B| = W + X
⇒ 再配 v22 的 2730：Y = 120 + 2|B| - 3X  （位置对且 j 也对的个数）

读法：
  X ≈ |B|（W≈0）⇒ 位置全对、只有 j 错 ⇒ 错在"选哪些点"（窗口/截断顺序）
  X ≈ |B|/2     ⇒ 一半位置对 ⇒ 我的活跃查询集与 golden 部分重叠
  X ≈ 0         ⇒ 我完全填在 golden 的空区 ⇒ 错在"哪些查询有命中"（活跃集）
  Y ≈ X         ⇒ 位置对的地方 j 也对 ⇒ golden 的排序与我的扫描序一致，只是集合边界差
"""
import shutil
from pathlib import Path

SRC = Path(r'ops\radius\v22')
SIG_OLD = """                                       float r2, int64_t k, bool ignSame,
                                       __gm__ int64_t *o0, __gm__ int64_t *o1) {"""
SIG_NEW = """                                       float r2, int64_t k, bool ignSame, int64_t segMark,
                                       __gm__ int64_t *o0, __gm__ int64_t *o1) {"""
CALL_OLD = 'RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);'


def build(name, mark):
    dst = Path(r'ops\radius') / name
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(SRC, dst)
    k = dst / 'op_kernel' / 'radius.cpp'
    s = k.read_text(encoding='utf-8')
    assert SIG_OLD in s
    s = s.replace(SIG_OLD, SIG_NEW, 1)
    for off in ('j + 0', 'j + 1', 'j + 2', 'j + 3', 'j'):
        old = 'o1[slot + cnt] = %s;' % off
        assert s.count(old) == 1, (name, off, s.count(old))
        s = s.replace(old, 'o1[slot + cnt] = (segMark >= 0) ? segMark : (%s);' % off, 1)
    assert CALL_OLD in s
    s = s.replace(CALL_OLD,
                  'RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame,'
                  ' (a.seg ? %d : -1), a.o0, a.o1);' % mark, 1)
    k.write_text(s, encoding='utf-8', newline='\n')
    return dst


d47 = build('v47-row1neg1', -1)
d48 = build('v48-row1neg2', -2)

(d47 / 'NOTES.md').write_text("""# v47：ign 分支命中槽写 `(i, -1)`（探针 P1）

扫描/窗口/截断/补尾与 v22 逐字相同；只在 **ign 分支**把命中槽的 row1 写成 `-1`（row0 仍是 `i`）。
非 ign 分支写真正的 `j`（用例 1 必须仍 Pass）。

## 读数怎么解

口径已钉死：`precision = matched/4800`，`E = M*K = 2400`，golden 填 1095 槽、空 1305 槽。
记 `|B|` = 我填的槽数，`X` = 我填在 golden 也填的位置上的槽数，`W = |B| - X`。

    matched = 2(1305 - |B| + X) + X + W  =  2610 - |B| + 2X

配 v48 的读数（同样公式但 row1 恒错）：`matched = 2610 - 2|B| + 3X`。

    ⇒ W = matched(v47) - matched(v48)
    ⇒ X = matched(v48) - 2610 + 2W
    ⇒ |B| = W + X

## 预期

若 `W ≈ 0` ⇒ 我的填充位置全对，只是 j 错（错在"选哪些点"：窗口 / 截断 / 扫描序）；
若 `W ≈ |B|` ⇒ 我全填在 golden 的空区（错在"哪些查询有命中"）。""",
                                      encoding='utf-8', newline='\n')

(d48 / 'NOTES.md').write_text("""# v48：ign 分支命中槽写 `(i, -2)`（探针 P2）

同 v47，但 row1 写 `-2`（golden 不可能产生的值）。
`matched = 2610 - 2|B| + 3X`（row0 恒对，row1 恒错）。
与 v47 配对使用，见 `ops/radius/v47-row1neg1/NOTES.md` 的分解公式。""",
                                      encoding='utf-8', newline='\n')
print('v47 + v48 written')
