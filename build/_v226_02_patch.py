# -*- coding: utf-8 -*-
"""[v226] 只改 op_kernel/radius.cpp 一处语义：
    查询 i 的 x 批号 从 `对 ptr_y 二分 + 随 i 单调前进` 改成 `对 ptr_x 二分`
    （b = upper_bound(ptr_x, i) - 1，钳到 [0, bx-1]）。

保留（一个字符都不许动）：
  * 环绕扫描顺序（从 px[b] 起 xf, xf+1, ..., n-1, 0, ..., xf-1）
  * "按扫描序取前 K"（不是按距离）
  * `d2 <= r*r`
  * row0 = i / row1 = 全局 j / 未命中 (-1,-1)
  * k==0 / r<=0 / n==0 的守卫
  * seg = (bx > 1) 的门控结构
  * 剔除基准仍是 (j - px[b]) == (i - py[b])（b 是新的 ptr_x 批号；py[b] 原样取）

写文件显式 newline='\n'，写完断言：无 CRLF、无控制字符（除 \n \t）。

用法：python build/_v226_02_patch.py
"""
import hashlib
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan', 'op_kernel', 'radius.cpp')
DST = os.path.join(ROOT, 'ops', 'radius', 'v226-pxbatch', 'op_kernel', 'radius.cpp')
REF = os.path.join(ROOT, 'tools', 'radius_ref.py')
LOG = os.path.join(ROOT, 'build', '_v226_02_patch.log')

OLD_C7 = (
    "//   C7 禁止跨 batch 配对：x 范围只取 ptr_x[b]，b 是查询 i 在 ptr_y 里所属的批\n"
)
NEW_C7 = (
    "//   C7 [v226] 查询 i 的 x 批号 = upper_bound(ptr_x, i) - 1（钳到 [0, bx-1]）；\n"
    "//      x 范围取 ptr_x[b] 起的环绕窗，b 由 ptr_x 定，不是 ptr_y\n"
)

OLD_A = """// 一个核负责的查询区间 [q0, q1)：批号从二分起头，之后随 i 单调前进（O(B + 查询数)）
template <int DD, bool FP16>
__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
    int64_t b = 0;
    // 查询 q0 落在 y 的哪个 batch：二分（B 可能到 1e6，不能线性找）
    if (a.by > 0) {
        int64_t lo = 0;
        int64_t hi = a.by - 1;
        while (lo < hi) {
            const int64_t mid = (lo + hi + 1) >> 1;
            if (a.py[mid] <= a.q0) {
                lo = mid;
            } else {
                hi = mid - 1;
            }
        }
        b = lo;
    }
    for (int64_t i = a.q0; i < a.q1; ++i) {
        // 批边界只前进：i 单调 ⇒ b 单调
        while ((b + 1) < a.by && a.py[b + 1] <= i) {
            ++b;
        }
"""

NEW_A = """// 一个核负责的查询区间 [q0, q1)
template <int DD, bool FP16>
__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
    for (int64_t i = a.q0; i < a.q1; ++i) {
        // [v226] 查询 i 落在哪个 **x** 批：对 ptr_x 二分 ⇒ b = upper_bound(ptr_x, i) - 1，
        //   并钳到 [0, bx-1]（lo 从 0 起、hi = bx-1 ⇒ 结果天然在区间内；bx == 0 时 b = 0）。
        //   依据 = 题面 L254 自己的括号原文「同一 batch 内即 j = i - ptr_x[b]」——那里写的
        //   就是 ptr_x，不是 ptr_y。v218 与它之前的炮用的全是 searchsorted(ptr_y)-1，
        //   这一格一次都没打过（唯一变量只有"落批用哪根指针"）。
        //   ptr_x 单调不减（题面 L267）⇒ 本二分与参照的 searchsorted(px,i,'right')-1 同值。
        int64_t b = 0;
        if (a.bx > 0) {
            int64_t lo = 0;
            int64_t hi = a.bx - 1;
            while (lo < hi) {
                const int64_t mid = (lo + hi + 1) >> 1;
                if (a.px[mid] <= i) {
                    lo = mid;
                } else {
                    hi = mid - 1;
                }
            }
            b = lo;
        }
"""

OLD_B = """        // [v21] ign 为真 ⇒ 批内窗口；ign 为假 ⇒ v12 的全量窗口（用例 1 已 Pass 的路径，不改）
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
"""

NEW_B = """        // [v21] ign 为真 ⇒ 批内窗口；ign 为假 ⇒ v12 的全量窗口（用例 1 已 Pass 的路径，不改）
        // [v226] 剔除基准原样取 py[b]（b 是上面新的 ptr_x 批号）：只换"落批用哪根指针"，
        //   不把剔除改成全局 j == i（那是 v224 的另一个包）。py 的合法下标是 0..by，故
        //   b == by 时照参照原样读 py[by]（= m，端点值）；只有 b > by（ptr_y 的批数真的
        //   比 ptr_x 少）才走原有"空窗"退化路径（整段 (-1,-1)），不越界读 py[b]。
        const bool bq = (b < a.bx) && (b <= a.by);
        const int64_t yb = (a.seg && bq) ? a.py[b] : 0;
        int64_t xb = 0;
        int64_t xe = a.n;
        if (a.seg) {
            if (bq) {
                xb = a.px[b];
                xe = a.n;          // [v84] 后缀窗：从本 batch 起点扫到数组末尾
            } else {
                xb = 0;
                xe = 0;
            }
        }
"""


def md5(path):
    with open(path, 'rb') as fh:
        return hashlib.md5(fh.read()).hexdigest()


def main():
    with io.open(SRC, 'r', encoding='utf-8', newline='') as fh:
        src = fh.read()
    assert '\r' not in src, 'v218 kernel 不是 LF-only？！'
    old_md5 = md5(SRC)
    ref_md5 = md5(REF)

    txt = src
    for old, new, tag in ((OLD_C7, NEW_C7, 'C7 注释'),
                          (OLD_A, NEW_A, '落批算法（ptr_y -> ptr_x 二分）'),
                          (OLD_B, NEW_B, 'yb/窗 守卫（b>=by 退化路径）')):
        n = txt.count(old)
        assert n == 1, '%s: 命中 %d 次（要求恰好 1 次）' % (tag, n)
        txt = txt.replace(old, new)

    assert txt != src
    with io.open(DST, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(txt)
    with open(DST, 'rb') as fh:
        data = fh.read()
    assert b'\r\n' not in data, 'CRLF!'
    assert b'\r' not in data, 'CR!'
    bad = [c for c in data if c < 0x20 and c not in (0x09, 0x0a)]
    assert not bad, '控制字符: %r' % bad[:10]
    assert md5(REF) == ref_md5 == '3d64739d32615330fdaaf7fdb05d4d3a', 'radius_ref.py 被改过？'

    new_md5 = md5(DST)
    nlines = txt.count('\n')
    lines = [
        'kernel  v218 md5 = %s  bytes = %d' % (old_md5, len(src.encode('utf-8'))),
        'kernel  v226 md5 = %s  bytes = %d  lines = %d' % (new_md5, len(data), nlines),
        'radius_ref.py md5 = %s（只读，未改；本次 cell_diff 实际使用的就是这一版）' % ref_md5,
        'CRLF=%d  CR=%d  ctrl(0x00-0x1F 除 \\n\\t)=%d' % (
            data.count(b'\r\n'), data.count(b'\r'), len(bad)),
        'patch: 3 处替换（1 处语义：落批 ptr_y->ptr_x；2 处注释/守卫）',
        'WROTE %s' % DST,
    ]
    text = '\n'.join(lines) + '\n'
    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)
    print(text, end='')


if __name__ == '__main__':
    main()
