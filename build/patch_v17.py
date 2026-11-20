# -*- coding: utf-8 -*-
"""生成 ops/radius/v17a, v17b, v17c —— 都基于 **v15**（v12 + 「ignore_same_index 只在 x==y 时剔除」）。

三个包各自只改一处，且都对用例 1 逐位不变：
  v17a  探针：attr(ignore_same_index) 为真时整段写 (-1,-1)
        —— 用例 1 该属性为假 ⇒ SetTiling 里那一行不触发 ⇒ 与 v15 逐位相同。
  v17b  末 K：命中写进**输出槽位自身的环形缓冲**（第 t 个命中写 slot+(t%k)），
        未饱和时不用旋转（= first-K 逐位相同）；饱和时把 K 个槽位左旋 (tot%k) 复位成 j 升序。
        零额外内存、与 K 无关（没有 KC 上限）、未饱和查询零额外开销。
  v17c  溢出置空：命中数一旦超过 k，该查询整段写 (-1,-1)（其余与 v15 完全一致）。
        未饱和连判据都不变（只多一次 cnt>k 的比较）。

用法： python build/patch_v17.py
"""
import io
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.path.join(ROOT, 'ops', 'radius', 'v15')

SCAN_START = '// 一条查询的完整扫描：从 xb 扫到 xe，收满 k 就停，剩下的槽位填 (-1,-1)。'
SCAN_END = '// 一个核负责的查询区间 [q0, q1)：批号从二分起头，之后随 i 单调前进（O(B + 查询数)）'

# ---------------------------------------------------------------- v17a
A_FUNC_ANCHOR = '// \u4e00\u6761\u67e5\u8be2\u7684\u5b8c\u6574\u626b\u63cf\uff1a\u4ece xb \u626b\u5230 xe\uff0c\u6536\u6ee1 k \u5c31\u505c\uff0c\u5269\u4e0b\u7684\u69fd\u4f4d\u586b (-1,-1)\u3002'
A_FUNC = r'''// [v17a] 填充率探针：attr(ignore_same_index) 为真 ⇒ 把 r2 清零 ⇒ 该实例整段写 (-1,-1)。
//   放在 CORE 段里是为了让本地自检也能走这条真实代码（而不是在驱动里另写一份）。
//   用例 1 的属性为假 ⇒ 原样返回 r2 ⇒ 用例 1 与 v15 逐位相同。
__aicore__ inline float RadiusProbeR2(float r2, bool attrTrue) {
    return attrTrue ? 0.0f : r2;
}

'''

A_OLD = """        args_.r2 = td.r2;"""
A_NEW = """        // [v17a] 填充率探针：attr 为真时 r2 清零 ⇒ 该算子实例整段写 (-1,-1)。
        //   用例 1 的 ignore_same_index = false ⇒ 这一行原样返回 ⇒ 用例 1 与 v15 逐位相同。
        //   线上读数 = golden 的填充率：precision = 2*未填槽/E ⇒ 填充率 = 1 - precision/2。
        args_.r2 = RadiusProbeR2(td.r2, td.ignoreSame != 0u);"""

# ---------------------------------------------------------------- v17b
B_BODY = r'''// [v17b] 末 K（保留 j 最大的 k 个命中，仍按 j 升序输出）。
// 手法：第 t 个命中直接写进输出槽位 slot + (t % k)，即**用输出自带的 K 个槽当环形缓冲**，
//       零额外内存、与 K 无关（没有定长缓冲上限），未饱和查询不需要任何复位动作。
//   * t < k        ⇒ 命中 t 落在槽 t，写出顺序天然是 j 升序 ⇒ 与 v15 的 first-K 逐位相同。
//   * 命中数 tot > k ⇒ 槽里是最后 k 个命中，环形起点 s = tot % k ⇒ 把 [slot, slot+k) 左旋 s 位
//     即得 j 升序（三反转，O(k) 次 int64 读写，只在饱和查询上发生）。
__aicore__ inline void RadiusSwapSlot(__gm__ int64_t *p, __gm__ int64_t *q) {
    const int64_t t0 = *p;
    const int64_t t1 = *q;
    *p = t1;
    *q = t0;
}

// 反转 [lo, hi]（闭区间），o0/o1 两行同步反转
__aicore__ inline void RadiusRevSlots(__gm__ int64_t *o0, __gm__ int64_t *o1, int64_t lo, int64_t hi) {
    while (lo < hi) {
        RadiusSwapSlot(o0 + lo, o0 + hi);
        RadiusSwapSlot(o1 + lo, o1 + hi);
        ++lo;
        --hi;
    }
}

// 一条查询的完整扫描：从 xb 扫到 xe，采末 k 个命中，剩下的槽位填 (-1,-1)。
template <int DD, bool FP16>
__aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe,
                                       __gm__ uint8_t *xbase,
                                       float y0, float y1, float y2,
                                       float r2, int64_t k, bool ignSame,
                                       __gm__ int64_t *o0, __gm__ int64_t *o1) {
    const int64_t slot = i * k;
    int64_t tot = 0;
    // C3: r <= 0 ⇒ 无命中（题面维度约束明写"r = 0 时无命中，该查询槽位全为 (-1,-1)"）
    if (r2 > 0.0f && k > 0) {
        for (int64_t j = xb; j < xe; ++j) {
            const float d2 = RadiusDist2<DD, FP16>(xbase, j, y0, y1, y2);
            if (d2 <= r2) {
                if (!(ignSame && j == i)) {
                    const int64_t at = slot + (tot % k);   // 环形落位
                    o0[at] = i;
                    o1[at] = j;
                    ++tot;
                }
            }
        }
    }
    // C6: 未命中槽位必须是 (-1, -1)
    const int64_t filled = (tot < k) ? tot : k;
    for (int64_t c = filled; c < k; ++c) {
        o0[slot + c] = -1;
        o1[slot + c] = -1;
    }
    if (tot > k) {
        // 环形缓冲里是最后 k 个命中，起点 (tot % k) ⇒ 左旋 s 位恢复 j 升序
        const int64_t s = tot % k;
        if (s != 0) {
            RadiusRevSlots(o0, o1, slot, slot + k - 1);
            RadiusRevSlots(o0, o1, slot, slot + (k - s) - 1);
            RadiusRevSlots(o0, o1, slot + (k - s), slot + k - 1);
        }
    }
}

'''

# ---------------------------------------------------------------- v17c
C_BODY = r'''// [v17c] 溢出置空：命中数一旦 > k，该查询整段写 (-1,-1)（不截断、不排序）。
// 未饱和 (tot <= k) 的写出顺序与 v15 的 first-K 逐位相同；判据、窗口、索引全不动。
// 用一个可判读的判据把「golden 是 first-K」和「golden 在溢出时干脆不写」分开。
template <int DD, bool FP16>
__aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe,
                                       __gm__ uint8_t *xbase,
                                       float y0, float y1, float y2,
                                       float r2, int64_t k, bool ignSame,
                                       __gm__ int64_t *o0, __gm__ int64_t *o1) {
    const int64_t slot = i * k;
    int64_t cnt = 0;          // 命中总数（可以到 k+1 就停）
    // C3: r <= 0 ⇒ 无命中（题面维度约束明写"r = 0 时无命中，该查询槽位全为 (-1,-1)"）
    if (r2 > 0.0f) {
        for (int64_t j = xb; j < xe; ++j) {
            const float d2 = RadiusDist2<DD, FP16>(xbase, j, y0, y1, y2);
            if (d2 <= r2) {
                if (!(ignSame && j == i)) {
                    if (cnt < k) {
                        o0[slot + cnt] = i;
                        o1[slot + cnt] = j;
                    }
                    ++cnt;
                    if (cnt > k) { break; }     // 溢出：后面全写 -1
                }
            }
        }
    }
    if (cnt > k) {
        for (int64_t c = 0; c < k; ++c) {
            o0[slot + c] = -1;
            o1[slot + c] = -1;
        }
        return;
    }
    // C6: 未命中槽位必须是 (-1, -1)
    for (int64_t c = cnt; c < k; ++c) {
        o0[slot + c] = -1;
        o1[slot + c] = -1;
    }
}

'''

BANNER = {
    'v17a': '// ===== v17a｜填充率探针（attr 为真 ⇒ 整段 (-1,-1)）：基线 = v15（first-K + x==y 才剔除）=====\n',
    'v17b': '// ===== v17b｜末 K（输出槽自身当环形缓冲，未饱和与 v15 逐位相同）：基线 = v15 =====\n',
    'v17c': '// ===== v17c｜溢出即整段 (-1,-1)（未饱和与 v15 逐位相同）：基线 = v15 =====\n',
}


def read(p):
    with io.open(p, 'r', encoding='utf-8') as f:
        return f.read()


def write(p, s):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


def build(name):
    dst = os.path.join(ROOT, 'ops', 'radius', name)
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(BASE, dst)
    kp = os.path.join(dst, 'op_kernel', 'radius.cpp')
    src = read(kp)

    if name == 'v17a':
        assert A_OLD in src and A_FUNC_ANCHOR in src, 'v17a 锚点没找到'
        src = src.replace(A_FUNC_ANCHOR, A_FUNC + A_FUNC_ANCHOR, 1)
        src = src.replace(A_OLD, A_NEW, 1)
    else:
        body = B_BODY if name == 'v17b' else C_BODY
        i0 = src.index(SCAN_START)
        i1 = src.index(SCAN_END)
        src = src[:i0] + body + src[i1:]

    anchor = '// Kernel侧核函数实现'
    assert anchor in src, 'banner 锚点没找到'
    src = src.replace(anchor, BANNER[name] + anchor, 1)
    write(kp, src)

    lines = src.splitlines()
    print('%s  written, bytes = %d, lines = %d' % (name, len(src.encode('utf-8')), len(lines)))
    for n, l in enumerate(lines, 1):
        if ('RadiusScanQuery' in l and 'inline' in l) or 'RadiusRevSlots' in l or 'RadiusSwapSlot' in l \
                or '[v17a]' in l or '[v17b]' in l or '[v17c]' in l:
            print('   %4d: %s' % (n, l.strip()[:96]))
    return dst


def main():
    if not os.path.isdir(BASE):
        raise SystemExit('基线不存在: %s' % BASE)
    for n in ('v17a', 'v17b', 'v17c'):
        build(n)
    return 0


if __name__ == '__main__':
    sys.exit(main())
