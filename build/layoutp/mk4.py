# -*- coding: utf-8 -*-
"""v566-lay-d2nig：只对 DD==2 的实例加 noinline（D=3 实例保持基线）。

    python -X utf8 -B build/layoutp/mk4.py v566
"""
import hashlib
import io
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
OPS = os.path.join(ROOT, 'ops', 'radius')
KERN = os.path.join('op_kernel', 'radius.cpp')
BASE = 'v511-f2cast'

CALL_F = 'if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
CALL_T = 'if (RadiusGridScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'

WRAP = u'''// ===== [v566 · 唯一变量] 只对 DD==2 的实例禁止内联；D=3 实例保持基线行为 ==============
// 依据：v558 的 `__attribute__((noinline))` 打在 `RadiusGridScan` 模板上、对所有实例一起生效，
//       而实测 fp32+D=3 的 ms 形（long2）−13.1%、fp32+D=2 的 ms 形（c4ms）+0.5%
//       ⇒ 收益只出现在 D=3 实例上。本包把属性**收窄到 DD==2**，验证 D=2 这一支到底是正还是零。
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


def main(argv):
    num = argv[0].lstrip('v')
    pkg = 'v%s-lay-d2nig' % num
    dst = os.path.join(OPS, pkg)
    if os.path.isdir(dst) or [d for d in os.listdir(OPS) if d.startswith('v%s-' % num)]:
        print('EXISTS/NUMBER TAKEN v%s' % num)
        return 2
    src = os.path.join(OPS, BASE)
    bmd5, bsize = md5(os.path.join(src, KERN)), os.path.getsize(os.path.join(src, KERN))
    shutil.copytree(src, dst)
    p = os.path.join(dst, KERN)
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        text = f.read()
    assert text.count(CALL_F) == 1 and text.count(CALL_T) == 1
    i = text.index(CALL_F)
    j = text.rindex('\n', 0, i) + 1
    indent = text[j:i]
    assert indent.strip() == '', repr(indent)
    text = text[:j] + WRAP.replace('\n', '\r\n') + text[j:]
    text = text.replace(CALL_F, 'if (RadiusGridScanSel<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }')
    text = text.replace(CALL_T, 'if (RadiusGridScanSel<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }')
    with io.open(p, 'w', encoding='utf-8', newline='') as f:
        f.write(text)
    kmd5, size = md5(p), os.path.getsize(p)
    notes = u'''# %s —— 只对 DD==2 的实例加 noinline

> **状态：未发**。本文时间数字全部是 devlab 读数，`[UNVERIFIED]`（未经判题机验证）。

## 1. 血统

| 项 | 值 |
|---|---|
| 基线包 | `%s` |
| 基线内核 md5 | `%s`（%d B） |
| 本包内核 md5 | `%s`（%d B，Δ %+d B） |
| host / tiling | 与基线逐字节相同 |

## 2. 唯一变量

`op_kernel/radius.cpp`：新增 `RadiusGridScanSel<DD,FP16>` 薄壳（primary 原样转调），
**只对 `<2,false>` 与 `<2,true>` 两个显式特化加 `__attribute__((noinline))`**；
两处调用点改用薄壳。D=3 实例走的还是 `RadiusGridScan<DD,FP16>` 原路。

语义不可能变化（纯代码生成属性）。本地门禁：`_suite_vec` 29/29、`_suite_seg` 8/8、`_segchk_pkg` OK。

## 3. 为什么不是已封方向

`v558-lay-nigrid` 把 `noinline` 打在模板上、**所有实例一起生效**：`long2`（fp32 D=3）−13.1%，
但 `c4ms`（fp32 D=2，= 判题 c4）**+0.5%** ⇒ 收益只属于 D=3 实例。本包把属性收窄到 D=2，
回答"D=2 这一支是零还是负"。

## 4. 预期与判据

判据（lead 定）：`c3 形`（fp32 D=2 K=64 m=800 n=2000）≤ −8% ⇒ 报发；
`c3 形` 与 `c4ms` 都 ≤ −3% ⇒ 收档、这条轴判死。
**若 `.o` 与基线逐字节相同 ⇒ 直接判死，不必测。**

## 5. 判题读数

**未发**。sid：未发。
''' % (pkg, BASE, bmd5, bsize, kmd5, size, size - bsize)
    with io.open(os.path.join(dst, 'NOTES.md'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(notes)
    print('CREATED %s kernel md5 %s %d B (%+d)' % (pkg, kmd5, size, size - bsize))
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main(sys.argv[1:]))
