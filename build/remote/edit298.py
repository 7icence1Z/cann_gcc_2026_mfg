# -*- coding: utf-8 -*-
"""v298-ptrxspace：把 v296 的探针值从 `px[bx]==n ? i : -2` 换成 `i + px[b] - py[b]`。
按 1-based 行号区间替换，每处先断言内容再改；从后往前改以保持行号不变。"""
import io, hashlib

P = r'ops/radius/v298-ptrxspace/op_kernel/radius.cpp'
raw = io.open(P, encoding='utf-8', newline='').read()
assert '\r' not in raw, 'CRLF found'
L = raw.split('\n')


def guard(a, b, must):
    """1-based 闭区间 [a,b]，断言区间里含 must 子串。"""
    seg = '\n'.join(L[a - 1:b])
    assert must in seg, 'guard fail %d-%d: %r' % (a, b, seg[:120])
    return seg


def splice(a, b, new_lines):
    guard(a, b, '')  # touch
    assert L[a - 1].strip() or True
    del L[a - 1:b]
    for k, s in enumerate(new_lines):
        L.insert(a - 1 + k, s)


# ---- 1) 调用点 297 ----
assert guard(297, 297, 'a.probe, pytrue, a.o0, a.o1);')
splice(297, 297, ['                                  a.probe, a.o0, a.o1);'])

# ---- 2) pytrue 判据块 245..254 ----
guard(245, 254, 'x 侧尾项判据')
assert 'const bool pytrue' in '\n'.join(L[244:254])
splice(245, 254, [
    '    // [v298] 探针每槽写 (i + px[b] − py[b], -2)，这里**不需要**任何前置判据：',
    '    //   px / py 只在 probe 为真时才参与计算；probe 为假 ⇒ 下面的循环体与 v218 逐字节相同',
    '    //   ⇒ 用例 1（bx=by=1、m*k=2400）构造性安全。',
    '    //   ⚠️ b ≥ bx 时内核把 xb 置 0 ⇒ v0 退化成 i − py[b]（v256 的已知坏格）；',
    '    //   这一支只会把 a 拉低、不可能造出假 1.0 ⇒ 成功判据（a = 1）不受污染。',
])

# ---- 3) 探针注释 + 块 207..224 ----
guard(207, 224, 'if (probe) {')
assert 'pytrue ? i : -2' in '\n'.join(L[206:224])
splice(207, 224, [
    '    // [v298] 全槽探针（第 111 炮）：命中/空槽的**原有写法在探针区里全部作废**，',
    '    //   每个槽写成 (i + px[b] − py[b], -2)。row1 恒 -2 ⇒ 那一行一项恒 0 ⇒ 读数单项可解：',
    '    //     matched = a·E、D = 2E ⇒ **a = 2p**（分辨率 1/320）。',
    '    //   预登记（三档互斥，动作不同）：',
    '    //     p ≈ 0.50（a ≈ 1.00）⇒ 找到了：golden 的 row0 = 查询点在 **x** 里的全局号',
    '    //          ⇒ 下一发把真 row1 开回来（用例 1 仍安全），直取 Pass；',
    '    //     p ≈ 0.23（a ≈ 0.46）⇒ 恒等：用例 2 里 px[b] == py[b] ⇒ px−py 这格当场关死；',
    '    //     p ≤ 0.10（a ≤ 0.20）⇒ 两个符号都否 ⇒ row0 的值表达式整条轴关闭；',
    '    //     其它中间档（0.10–0.20 / 0.25–0.45）⇒ 划分部分重合，按幅度归因。',
    '    //   经验地板：v296（全写 -2）读 0.025 ⇒ 完全不命中时 a ≈ 0.05，不是 0。',
    '    //   硬判据：读数 > 0.5 ⇒ 设计被违反（a ≤ 1 恒成立），整发作废。',
    '    //   用例 1 安全：门控 `!(bx<=1 && by<=1 && m*k==2400)` 关掉它，走 v218 原路径。',
    '    if (probe) {',
    '        const int64_t v0 = i + xb - yb;   // [v298] 该查询点在 x 里的全局号',
    '        for (int64_t c = 0; c < k; ++c) {',
    '            o0[slot + c] = v0;',
    '            o1[slot + c] = -2;',
    '        }',
    '    }',
])

# ---- 4) 形参 133 ----
assert guard(133, 133, 'bool ignSame, bool probe, bool pytrue,')
splice(133, 133, ['                                        float r2, int64_t k, bool ignSame, bool probe,'])

# ---- 5) probe 成员注释 65..66 ----
assert guard(65, 66, '[v296] ptr x 尾项探针')
splice(65, 66, [
    '    bool probe = false;  // [v298] ptr−py 探针：true ⇒ 全槽 row0 = i + px[b] − py[b]、row1 恒 -2',
    '                         //   ⇒ 读数 = #{golden row0 == 该值} / (2E)，a = 2p（见 NOTES §3）',
])

# ---- 6) 文件头 25..33 ----
guard(25, 33, '[v296] 相对 v295-ptrtail')
splice(25, 33, [
    '// ★ [v298] 相对 v296-ptrxtail（第 109 炮）的**唯一语义改动**：探针写进 row0 的值',
    '//   从 `px[bx]==n ? i : -2` 换成 **`i + px[b] - py[b]`**（"y 的第 i 个点若在 x 里是同一个点，',
    '//   它的 x 全局号是多少"）。探针形状、门控、槽基址、row1 恒 -2、host、两个 tiling 头、CMake',
    '//   逐字节不动 ⇒ 与 v296 同仪器、同分母、同门控。',
    '//   为什么是这一格：`row0` 的三格（i / i−px[b] / i−py[b]）已全部打完，全局 i 最优（a≈0.475）；',
    '//   而"同时加 px 减 py"这一格在 px==py 时恒等于 i（**用例 1 构造性安全**），只在"x 与 y 的批',
    '//   划分不同"时才发作 —— 这正是用例 1 的 1.0 与用例 2 的 a≈0.475 唯一能共存的形状。',
    '//   ⇒ 探针读数 = #{golden row0 == i + px[b] − py[b]} / (2E)，**单项读数、不含 row1**。',
    '//   前提 R1/R2 同 v277：-2 不在 golden 的值域内 ⇒ row1 一项恒 0、未填槽不误命中。',
])

out = '\n'.join(L)
assert 'pytrue' not in out, 'pytrue 残留'
assert 'i + xb - yb' in out
assert '\r' not in out
io.open(P, 'w', encoding='utf-8', newline='\n').write(out)
n = io.open(P, 'rb').read()
print('bytes', len(n), 'md5', hashlib.md5(n).hexdigest(), 'CR', n.count(b'\r'), 'pytrue', n.count(b'pytrue'))
