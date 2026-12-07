# -*- coding: utf-8 -*-
"""派生 build/_suite_seg.py：把驱动里的 `RadiusRunRange<DD, FP16>(a)` 换成
`RadiusRunRange<DD, FP16, true>(a)` ⇒ **实例化 µs 格那一支（SMALL_US = true）**。

为什么必须另跑一遍：`_suite_seg.py` 的驱动调用不带第三实参 ⇒ `SMALL_US` 取默认 `false`
⇒ `if constexpr (SMALL_US) { RadiusSmallDirect<...> }` 这一整块**从未被实例化**，
`RadiusSmallDirect` 的签名/函数体在本地门禁里是**死码**。而判题 c1/c2/c7/c8 走的就是
`KernelRadius<DT_X, true>` ⇒ 那一支才是真机上的 µs 四格。本派生脚本用 SEG 套件的 13 个
多批形状去驱动它，A 列（无 RADIUS_HAVE_VEC 标量链）对拍 B 列（向量 + SMALL_US=true）。

用途有二：
  1) **编译面**：证明 `RadiusSmallDirect(a, qs0, qs1, a0, b0, a1, b1, entryFull)` 的 8 实参
     调用与 `RadiusRunRange<DD,FP16,true>` 的实例化在本包源码里确实能编译；
  2) **语义面**：证明 c2 形状（fp32 / D=2 / bx>1 / n>=256）在 µs 分支下**不会**被
     `RadiusSmallDirect` 吃成错的顺序，而是回落到 `RadiusRunSegVec`（读数为 A==B）。

只读原脚本 + 只读内核；产物全部写 build/v2027_clean/。
"""
import io, os

src = os.path.join('build', '_suite_seg.py')
dst = os.path.join('build', 'v2027_clean', 'seg_smallus.py')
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
    "OUTD = os.path.join(ROOT, 'build', 'v2027_clean', '_suite_seg_smallus')")
# 变异锚点放宽：`ax.head = rb - ax.n0;` 在 fp32/fp16 两条向量臂里各出现一次
sub("assert core.count(old) == 1, ('", "assert core.count(old) >= 1, ('")

anchor = "    drv = '\\n'.join(l for l in drv.split('\\n') if 'shim_fp16.h' not in l)\n"
assert s.count(anchor) == 1, s.count(anchor)
inject = anchor + (
    "    # ---- [派生点] 实例化 µs 分支：SMALL_US = true ----\n"
    "    assert drv.count('RadiusRunRange<DD, FP16>(a);') == 1, drv.count('RadiusRunRange<DD, FP16>(a);')\n"
    "    drv = drv.replace('RadiusRunRange<DD, FP16>(a);', 'RadiusRunRange<DD, FP16, true>(a);')\n"
)
s = s.replace(anchor, inject)

io.open(dst, 'w', encoding='utf-8', newline='\n').write(s)
print('wrote', dst)
