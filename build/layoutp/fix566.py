# -*- coding: utf-8 -*-
"""修 v566：薄壳必须插在**命名空间作用域**（RadiusGridScan 定义之后），不能插在调用点前（那是块作用域）。"""
import hashlib
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
OPS = os.path.join(ROOT, 'ops', 'radius')
KERN = os.path.join('op_kernel', 'radius.cpp')
BASE = 'v511-f2cast'
PKG = 'v566-lay-d2nig'

CALL_F = 'if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
CALL_T = 'if (RadiusGridScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
DEF = '__aicore__ inline bool RadiusGridScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,'

WRAP = u'''// ===== [v566 · 唯一变量] 只对 DD==2 的实例禁止内联；D=3 实例保持基线行为 ==============
// 依据：v558 的 `__attribute__((noinline))` 打在 `RadiusGridScan` 模板上、对所有实例一起生效，
//       而实测 fp32+D=3 的 ms 形（long2）−13.1%、fp32+D=2 的 ms 形（c4ms）+0.5%
//       ⇒ 收益只出现在 D=3 实例上。本包把属性**收窄到 DD==2**，验证 D=2 这一支是零还是负。
// 手法：显式特化两个薄壳（fp32/fp16 各一个），primary 模板原样转调 ⇒ D=3 走得还是原来那条路。
template <int DD, bool FP16>
__aicore__ inline bool RadiusGridScanSel(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                         int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    return RadiusGridScan<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);
}
template <>
__aicore__ __attribute__((noinline)) bool RadiusGridScanSel<2, false>(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    return RadiusGridScan<2, false>(a, qs0, qs1, a0, b0, a1, b1);
}
template <>
__aicore__ __attribute__((noinline)) bool RadiusGridScanSel<2, true>(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                                                     int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    return RadiusGridScan<2, true>(a, qs0, qs1, a0, b0, a1, b1);
}
'''


def md5(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest().upper()


b = os.path.join(OPS, BASE, KERN)
k = os.path.join(OPS, PKG, KERN)
with io.open(b, 'r', encoding='utf-8', newline='') as f:
    text = f.read()
assert text.count(DEF) == 1 and text.count(CALL_F) == 1 and text.count(CALL_T) == 1
i = text.index(DEF)
i = text.index('{', i)
depth = 0
for pos in range(i, len(text)):
    if text[pos] == '{':
        depth += 1
    elif text[pos] == '}':
        depth -= 1
        if depth == 0:
            break
nl = text.index('\n', pos) + 1
text = text[:nl] + WRAP.replace('\n', '\r\n') + text[nl:]
text = text.replace(CALL_F, 'if (RadiusGridScanSel<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }')
text = text.replace(CALL_T, 'if (RadiusGridScanSel<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }')
with io.open(k, 'w', encoding='utf-8', newline='') as f:
    f.write(text)
print('kernel rewritten %s %d B (%+d)' % (md5(k), os.path.getsize(k), os.path.getsize(k) - os.path.getsize(b)))
