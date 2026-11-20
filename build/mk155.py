# -*- coding: utf-8 -*-
import io, os, shutil, re
src = r'ops/radius/v115-suffixlocal'
dst = r'ops/radius/v155-closedbx'
if os.path.isdir(dst): shutil.rmtree(dst)
shutil.copytree(src, dst)

kp = os.path.join(dst, 'op_kernel/radius.cpp')
t = io.open(kp, encoding='utf-8').read()
orig = t

# 1) 剔除条件回到题面字面：全局序号 j == i
for c in (0, 1, 2, 3):
    a = 'if (!(ignSame && ((j + %d) - xb) == (i - yb))) {' % c
    b = 'if (!(ignSame && (j + %d) == i)) {' % c
    assert a in t, a
    t = t.replace(a, b)
a = 'if (!(ignSame && (j - xb) == (i - yb))) {'
b = 'if (!(ignSame && j == i)) {'
assert a in t
t = t.replace(a, b)

# 2) 去掉 yb 形参
a = 'float r2, int64_t k, bool ignSame,'
assert a in t
t = t.replace('int64_t xb, int64_t xe, int64_t yb,\n', 'int64_t xb, int64_t xe,\n')
t = t.replace('RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x', 'RadiusScanQuery<DD, FP16>(i, xb, xe, a.x')

# 3) 窗口：v01 的闭合窗（题面「禁止跨 batch 配对」）
old = '''        // [v21] ign 为真 ⇒ 批内窗口；ign 为假 ⇒ v12 的全量窗口（用例 1 已 Pass 的路径，不改）
        const int64_t yb = a.seg ? a.py[b] : 0;
        int64_t xb = 0;
        int64_t xe = a.n;
        if (a.seg) {
            if (b < a.bx) {
                xb = a.px[b];
                xe = a.n;          // [v84] 后缀窗：从本 batch 起点扫到数组末尾
            } else {
                xb = 0;
                xe = 0;
            }
        }
'''
new = '''        // [v155] 回到题面字面语义：闭合窗 [ptr_x[b], ptr_x[b+1])，禁止跨 batch 配对。
        //   左端 = 本 y 批对应的 x 批起点；右端 = 该 x 批的终点。
        //   安全性：用例 1 今日为单批（bx=1, px=[0,N]）⇒ 本块退化为 [0,N)，与已 Pass 的全量窗逐位等价；
        //   昨天用例 1 曾是多批（v01 闭合窗错 199 处），但那是另一份 testcase 数据。
        int64_t xb = 0;
        int64_t xe = a.n;
        if (a.bx > 0 && a.by > 0) {
            const int64_t bb = (b < a.bx) ? b : (a.bx - 1);
            xb = a.px[bb];
            xe = a.px[bb + 1];
            if (xb < 0) { xb = 0; }
            if (xb > a.n) { xb = a.n; }
            if (xe > a.n) { xe = a.n; }
            if (xe < xb) { xe = xb; }
        }
'''
assert old in t
t = t.replace(old, new)
io.open(kp, 'w', encoding='utf-8', newline='\n').write(t)
print('kernel edited, delta chars =', len(t) - len(orig))

nt = io.open(os.path.join(dst, 'NOTES.md'), encoding='utf-8').read()
print('NOTES headings:', [ln for ln in nt.splitlines() if ln.startswith('#')][:8])
