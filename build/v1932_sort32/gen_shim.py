# -*- coding: utf-8 -*-
# 生成 v1932 专用向量桩 shim_sort32.h 与驱动 drv1932.cpp（**都在本目录新建，不改冻结文件**）。
#   1) shim_sort32.h = build/research/2dtile/shim2dt.h 逐字复制 +
#        (a) GatherMask 尾部 32 B 毒化（真机按 32 B 落盘，不按 calCount 截断 ⇒ 桩必须同构）
#        (b) 排序族 Sort32 / MrgSort / MrgSortSrcList / MrgSort4Info（本仓零先例 ⇒ 桩独立实现官方语义）
#        (c) Cast 三族补充（int32<->float、int32->int64）
#   2) drv1932.cpp = build/research/2dtile/drv.cpp + 排序计数器打印（ST4 行）
# 用法：python -B build/v1932_sort32/gen_shim.py
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SRC_SHIM = os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h')
SRC_DRV = os.path.join(ROOT, 'build', 'research', '2dtile', 'drv.cpp')
OUT_SHIM = os.path.join(HERE, 'shim_sort32.h')
OUT_DRV = os.path.join(HERE, 'drv1932.cpp')

POISON_ANCHOR = '    selectCnt = (uint64_t)w;\n'
POISON_DEF_ANCHOR = 'struct GatherMaskParams {\n'
SORT_ANCHOR = '}  // namespace AscendC'
DRV_RESET_ANCHOR = '    AscendC::g_n_get_gm = 0; AscendC::g_n_bar = 0;\n'
DRV_CALL_ANCHOR = '        RadiusRunRange<DD, FP16>(a);\n'
DRV_ALIGN_DEF_ANCHOR = 'static int g_fail = 0;\n'
DRV_INC_ANCHOR = '#include <cstring>\n'
DRV_BIG_ANCHOR = '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);\n'
DRV_OUT_ANCHOR = '    std::vector<int64_t> out;\n'
DRV_SIG_ANCHOR = 'static void run_one(CaseIn &c, std::vector<int64_t> &out, int64_t bn, int64_t qblk,\n'
DRV_ST3_ANCHOR = '    fprintf(stderr, "ST3 cmp=%lld gmsk=%lld cvi=%lld\\n",\n'

POISON_BLOCK = '''    selectCnt = (uint64_t)w;
    // [v1932] 真机按 32 B 落盘（AGENTS.md §4.1）：[w, roundup8(w)) 会被写成**未定义值**。
    //   桩若不毒化，"读了被写坏的尾 lane"这类 bug 在本地 100% 全绿、到真机才炸。
    ShimTailPoison(dst, w);
'''

# 毒化辅助必须**先于** GatherMask 定义（放在 GatherMaskParams 之前）
POISON_DEF_BLOCK = r'''// ---- [v1932] 32 B 落盘毒化辅助（供 GatherMask 用；Sort32/MrgSort 见文件尾）----
template <typename T> struct ShimPoison;
template <> struct ShimPoison<int32_t> { static int32_t v() { return (int32_t)-424242; } };
template <> struct ShimPoison<float>   { static float   v() { return -7.0e29f; } };
template <> struct ShimPoison<int64_t> { static int64_t v() { return (int64_t)-424242; } };

// int32 平面毒 -424242 ⇒ 进 score 链后 = +424242 ⇒ 排到最前 ⇒ 输出必错（golden 必抓到）；
// float 平面毒 -7e29 ⇒ 距离/掩码侧一律"不命中"（保守方向，不会造出假命中）。
template <typename T>
inline void ShimTailPoison(LocalTensor<T> &dst, uint32_t w) {
    const uint32_t w8 = (w + 7u) & ~7u;
    for (uint32_t i = w; i < w8; ++i) { dst.p[i] = ShimPoison<T>::v(); }
}

// 相对 UB 基址的字节偏移（对齐/重叠检查用）
template <typename T>
inline long long ShimUbOff(const LocalTensor<T> &t) {
    return (long long)(reinterpret_cast<const char *>(t.p) - reinterpret_cast<const char *>(g_vec_ub));
}

'''

SORT_BLOCK = r'''
// ==========================================================================
// [v1932] 排序族桩 —— 本仓**零先例**（MrgSort4 在 A2 不受支持），故按官方语义独立实现。
//   语义口径（逐条来自 DESIGN.md §1.1/§1.2 的官方摘录）：
//     Sort32 ：每个 repeat 处理 32 元素，按 score **降序**；同分按原下标**升序**。
//              输出每元素 8 B：低 4 B = score(float)，高 4 B = 原下标(uint32)。
//     MrgSort：把 ≤4 条**已降序**序列合并成一条降序序列；同分**保持源队列先后**（稳定）。
//              elementLengths[i] ∈ [0,4095]，validBit ∈ {3,7,15}，repeatTimes ∈ [1,255]。
//   真机红线（桩按真机拒，不按桩收）：src 8 B / dst 32 B 对齐、两缓冲不重叠。
//   任何违反 ⇒ 计数器 g_viol++ + stderr 一行 VIOL ⇒ Python 侧把该用例判错。
// ==========================================================================
static long long g_n_sort32 = 0;   // Sort32 调用数（证明机制真的执行了）
static long long g_n_sort32_cal = 0;  // 其中「布局标定」那一次（kernel 的 §9b 用 repeatTimes=1，
                                      //   每进入手臂的块各一次；查询调用一律 repeatTimes=4）
                                      //   ⇒ 插桩口径必须扣掉它，否则 nq 恒 = 查询数 + 块数。
static long long g_n_mrgsort = 0;  // MrgSort 调用数
static long long g_viol = 0;       // 对齐/参数违规数（>0 ⇒ 用例失败）

inline void ShimViol(const char *m, long long a, long long b) {
    ++g_viol;
    if (g_viol <= 8) { fprintf(stderr, "VIOL %s (%lld,%lld)\n", m, a, b); }
}

// ------------------------------------------------------------------ Sort32
inline void Sort32(LocalTensor<float> dst, const LocalTensor<float> &src0,
                   const LocalTensor<uint32_t> &src1, int32_t repeatTime) {
    ++g_n_vec; ++g_n_sort32;
    if (repeatTime == 1) { ++g_n_sort32_cal; }   // kernel §9b 的布局自检（每块一次）
    if (repeatTime < 0 || repeatTime > 255) { ShimViol("Sort32.repeatTimes", repeatTime, 255); return; }
    if ((ShimUbOff(dst) % 32) != 0) { ShimViol("Sort32.dstAlign32", ShimUbOff(dst), 32); return; }
    if ((ShimUbOff(src0) % 32) != 0) { ShimViol("Sort32.srcAlign32", ShimUbOff(src0), 32); return; }
    for (int32_t rp = 0; rp < repeatTime; ++rp) {
        const int32_t b = rp * 32;
        float    sc[32];
        uint32_t ix[32];
        bool     used[32];
        for (int32_t i = 0; i < 32; ++i) {
            sc[i]   = src0.p[b + i];
            ix[i]   = src1.p[b + i];
            used[i] = false;
        }
        // 选择排序 32 个：score 降序，同分下标升序（与官方 tie-break 一致）
        float *d = dst.p + rp * 64;                       // 8 B/元素 = 2 个 float 槽
        for (int32_t s = 0; s < 32; ++s) {
            int32_t bi = -1;
            for (int32_t i = 0; i < 32; ++i) {
                if (used[i]) { continue; }
                if (bi < 0) { bi = i; continue; }
                if (sc[i] > sc[bi] || (sc[i] == sc[bi] && ix[i] < ix[bi])) { bi = i; }
            }
            used[bi] = true;
            d[2 * s] = sc[bi];
            std::memcpy(&d[2 * s + 1], &ix[bi], 4u);      // 高 4 B = 下标（位型）
        }
    }
}

// ---------------------------------------------------------------- MrgSort
template <typename T>
struct MrgSortSrcList {
    LocalTensor<T> src0;
    LocalTensor<T> src1;
    LocalTensor<T> src2;
    LocalTensor<T> src3;
};

struct MrgSort4Info {
    uint16_t elementLengths[4];
    uint16_t validBit;
    uint16_t repeatTimes;
    bool     ifExhaustedSuspension;
};

template <typename T>
inline void MrgSort(const LocalTensor<T> &dst, const MrgSortSrcList<T> &srcList,
                    const MrgSort4Info &p) {
    ++g_n_vec; ++g_n_mrgsort;
    if ((ShimUbOff(dst) % 32) != 0) { ShimViol("MrgSort.dstAlign32", ShimUbOff(dst), 32); return; }
    const LocalTensor<T> *sl[4] = {&srcList.src0, &srcList.src1, &srcList.src2, &srcList.src3};
    long long tot = 0;
    for (int32_t k = 0; k < 4; ++k) {
        if ((ShimUbOff(*sl[k]) % 8) != 0) { ShimViol("MrgSort.srcAlign8", ShimUbOff(*sl[k]), 8); return; }
        if (p.elementLengths[k] > 4095) { ShimViol("MrgSort.len4095", p.elementLengths[k], 4095); return; }
    }
    if (p.validBit != 3 && p.validBit != 7 && p.validBit != 15) {
        ShimViol("MrgSort.validBit", p.validBit, 15); return;
    }
    for (int32_t k = 0; k < 4; ++k) {
        if ((p.validBit >> k) & 1) { tot += p.elementLengths[k]; }
    }
    {   // 两缓冲不重叠（dst 与每条 src 都不许重叠；按 8 B/元素算字节范围）
        const long long a0 = ShimUbOff(dst), a1 = a0 + 8 * tot;
        for (int32_t k = 0; k < 4; ++k) {
            if (!((p.validBit >> k) & 1)) { continue; }
            const long long b0 = ShimUbOff(*sl[k]);
            const long long b1 = b0 + 8 * (long long)p.elementLengths[k];
            if (!(a1 <= b0 || b1 <= a0)) { ShimViol("MrgSort.overlap", a0, b0); return; }
        }
    }
    if (p.repeatTimes < 1 || p.repeatTimes > 255) { ShimViol("MrgSort.repeatTimes", p.repeatTimes, 255); return; }
    if (p.repeatTimes != 1) { ShimViol("MrgSort.repeatTimes!=1(桩只实现 1)", p.repeatTimes, 1); return; }
    (void)p.ifExhaustedSuspension;
    int32_t cur[4] = {0, 0, 0, 0};
    for (long long s = 0; s < tot; ++s) {
        int32_t bk = -1;
        for (int32_t k = 0; k < 4; ++k) {
            if (!((p.validBit >> k) & 1)) { continue; }
            if (cur[k] >= (int32_t)p.elementLengths[k]) { continue; }
            if (bk < 0) { bk = k; continue; }
            // 稳定：同分保留先前的源（bk 更小）
            const float a = sl[k]->p[2 * (cur[k]) + 0];
            const float b = sl[bk]->p[2 * (cur[bk]) + 0];
            if (a > b) { bk = k; }
        }
        if (bk < 0) { break; }
        const int32_t e = cur[bk]++;
        dst.p[2 * s]     = sl[bk]->p[2 * e];
        std::memcpy(&dst.p[2 * s + 1], &sl[bk]->p[2 * e + 1], 4u);
    }
}

// ------------------------------------------------------- Cast 三族补充
// 本仓真机编过的形态：v371 `int<->float`（判题机 RE，但**编得过**）、v809 `int32->int64`（8/8 Pass）。
inline void Cast(LocalTensor<float> dst, const LocalTensor<int32_t> &src, RoundMode rm, uint32_t count) {
    ++g_n_vec;
    for (uint32_t i = 0; i < count; ++i) {
        const int32_t v = src.p[i];
        if (rm == RoundMode::CAST_FLOOR)      { dst.p[i] = (float)v; }   // v 已是整数
        else if (rm == RoundMode::CAST_CEIL)  { dst.p[i] = (float)v; }
        else if (rm == RoundMode::CAST_RINT)  { dst.p[i] = (float)v; }
        else                                  { dst.p[i] = (float)v; }
    }
}

inline void Cast(LocalTensor<int32_t> dst, const LocalTensor<float> &src, RoundMode rm, uint32_t count) {
    ++g_n_vec;
    for (uint32_t i = 0; i < count; ++i) {
        const float v = src.p[i];
        if (rm == RoundMode::CAST_FLOOR)      { dst.p[i] = (int32_t)std::floor(v); }
        else if (rm == RoundMode::CAST_CEIL)  { dst.p[i] = (int32_t)std::ceil(v); }
        else if (rm == RoundMode::CAST_RINT)  { dst.p[i] = (int32_t)std::nearbyint(v); }
        else                                  { dst.p[i] = (int32_t)v; }   // CAST_NONE = 截断
    }
}

inline void Cast(LocalTensor<int64_t> dst, const LocalTensor<int32_t> &src, RoundMode rm, uint32_t count) {
    (void)rm; ++g_n_vec;
    for (uint32_t i = 0; i < count; ++i) { dst.p[i] = (int64_t)src.p[i]; }
}

inline void Cast(LocalTensor<float> dst, const LocalTensor<int64_t> &src, RoundMode rm, uint32_t count) {
    (void)rm; ++g_n_vec;
    for (uint32_t i = 0; i < count; ++i) { dst.p[i] = (float)src.p[i]; }
}
'''

DRV_RESET_BLOCK = '''    AscendC::g_n_get_gm = 0; AscendC::g_n_bar = 0;
    g_n_sort32 = 0; g_n_sort32_cal = 0; g_n_mrgsort = 0; g_viol = 0;
'''

DRV_CALL_BLOCK = '''        // [v1932] 逐块插桩：本臂每查询必调一次 Sort32(repeatTimes=4)，另有 1 次布局标定
        //   Sort32(repeatTimes=1) ⇒ 口径 = Δsort32 − Δs32cal = 本块**真进入新臂**的查询数。
        const long long b32 = g_n_sort32 - g_n_sort32_cal;
        RadiusRunRange<DD, FP16>(a);
        fprintf(stderr, "BLK bid=%lld q0=%lld q1=%lld nq_ok=%lld\\n",
                (long long)bid, (long long)a.q0, (long long)a.q1,
                g_n_sort32 - g_n_sort32_cal - b32);
'''

DRV_ST3_BLOCK = '''    fprintf(stderr, "ST4 sort32=%lld s32cal=%lld mrgsort=%lld viol=%lld\\n",
            (long long)g_n_sort32, (long long)g_n_sort32_cal,
            (long long)g_n_mrgsort, (long long)g_viol);
    fprintf(stderr, "ST3 cmp=%lld gmsk=%lld cvi=%lld\\n",
'''

DRV_ALIGN_DEF_BLOCK = '''// [v1932] 32 B 对齐的 int64 缓冲（本地镜像真机）：真机输出张量 512 B 对齐，
//   而 std::vector 的堆块只有 16 B 对齐 ⇒ 手臂的「写基址 32 B 对齐」闸（G14，真机红线）
//   会按堆地址随机过/拒（实测 argc 少一个字符就翻脸）。这里让本地镜像也对齐，
//   否则那道闸在本地**不可判**。E 是 kk 的倍数、kk%4==0 ⇒ o1 = o0 + E 仍是 32 B 倍数。
template <class T, size_t A>
struct V1932AlignedAlloc {
    typedef T value_type;
    template <class U> struct rebind { typedef V1932AlignedAlloc<U, A> other; };
    V1932AlignedAlloc() {}
    template <class U> V1932AlignedAlloc(const V1932AlignedAlloc<U, A> &) {}
    T *allocate(size_t cnt) {
        size_t bytes = cnt * sizeof(T);
        void *q = _aligned_malloc(bytes ? bytes : A, A);
        if (!q) { throw std::bad_alloc(); }
        return reinterpret_cast<T *>(q);
    }
    void deallocate(T *q, size_t) { _aligned_free(q); }
    template <class U> bool operator==(const V1932AlignedAlloc<U, A> &) const { return true; }
    template <class U> bool operator!=(const V1932AlignedAlloc<U, A> &) const { return false; }
};
typedef std::vector<int64_t, V1932AlignedAlloc<int64_t, 64> > OutVec;
static int g_fail = 0;'''


def rd(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def wr(p, s):
    assert '\r\n' not in s, ('CRLF 污染: %s' % p)
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)
    # 落盘后再数一遍（防 newline 参数被环境覆盖）
    with io.open(p, 'rb') as f:
        b = f.read()
    assert b.count(b'\r\n') == 0, ('落盘出现 CRLF: %s' % p)
    assert b'\r' not in b, ('落盘出现裸 CR: %s' % p)
    return len(b)


def once(s, anchor, name):
    k = s.count(anchor)
    if k != 1:
        raise SystemExit('锚点 %s 出现 %d 次（要求恰好 1 次）' % (name, k))


def main():
    shim = rd(SRC_SHIM)
    once(shim, POISON_ANCHOR, 'GatherMask.selectCnt')
    once(shim, POISON_DEF_ANCHOR, 'GatherMaskParams')
    once(shim, SORT_ANCHOR, 'namespace AscendC 收尾')
    shim2 = shim.replace(POISON_DEF_ANCHOR, POISON_DEF_BLOCK + POISON_DEF_ANCHOR)
    shim2 = shim2.replace(POISON_ANCHOR, POISON_BLOCK)
    shim2 = shim2.replace(SORT_ANCHOR, SORT_BLOCK + '\n' + SORT_ANCHOR)
    n1 = wr(OUT_SHIM, shim2)

    drv = rd(SRC_DRV)
    once(drv, DRV_RESET_ANCHOR, 'drv 计数器清零')
    once(drv, DRV_CALL_ANCHOR, 'drv RadiusRunRange 调用')
    once(drv, DRV_ST3_ANCHOR, 'drv ST3 打印')
    once(drv, DRV_INC_ANCHOR, 'drv include cstring')
    drv = drv.replace(DRV_INC_ANCHOR, DRV_INC_ANCHOR + '#include <malloc.h>\n')
    once(drv, DRV_ALIGN_DEF_ANCHOR, 'drv g_fail')
    once(drv, DRV_BIG_ANCHOR, 'drv big 缓冲')
    once(drv, DRV_OUT_ANCHOR, 'drv out 缓冲')
    once(drv, DRV_SIG_ANCHOR, 'drv run_one 签名')
    drv = drv.replace(DRV_ALIGN_DEF_ANCHOR, DRV_ALIGN_DEF_BLOCK)
    drv = drv.replace(DRV_BIG_ANCHOR, '    OutVec big((size_t)(2 * E + 2 * PAD), 424242);\n')
    drv = drv.replace(DRV_OUT_ANCHOR, '    OutVec out;\n')
    drv = drv.replace(DRV_SIG_ANCHOR,
                      'static void run_one(CaseIn &c, OutVec &out, int64_t bn, int64_t qblk,\n')
    drv2 = drv.replace(DRV_RESET_ANCHOR, DRV_RESET_BLOCK)
    drv2 = drv2.replace(DRV_CALL_ANCHOR, DRV_CALL_BLOCK)
    drv2 = drv2.replace(DRV_ST3_ANCHOR, DRV_ST3_BLOCK)
    n2 = wr(OUT_DRV, drv2)

    print('shim_sort32.h  : %d B  (+%d)' % (n1, len(shim2) - len(shim)))
    print('drv1932.cpp    : %d B  (+%d)' % (n2, len(drv2) - len(drv)))
    print('RESULT: GEN OK')


if __name__ == '__main__':
    main()
