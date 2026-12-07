#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 v2062 包里的 RadiusCsrPrefixVec 整块替换成压缩版（只动本包内核，LF 写出）。"""
import io
import sys

p = "ops/radius/v2062-csr-prefix/op_kernel/radius.cpp"
t = io.open(p, encoding="utf-8", newline="").read()
i = t.find("// ===== [v2062]")
if i < 0:
    i = t.find("// [v2062] 阶段 3 的两条 O(C)")
j = t.index("template <int DD, bool FP16, class SyncFn>")
assert 0 <= i < j

NEW = '''// [v2062] 阶段 3 的两条 O(C) 标量前缀循环 -> Hillis-Steele 偏移视图向量前缀和。
//   `src`/`pre` 都是**精确整数**浮点（入场门已收 `n <= 2^23`）⇒ `Cast(CAST_ROUND)` 与出厂 `(int32_t)(x+0.5f)` 逐位相同。
//   `s = 1,2,4` 落点非 32 B 对齐 ⇒ `Gather` 平移（哨兵 `A[c8] = 0`）；`s >= 8` 天然对齐，但必须乒乓防原地重叠。
template <int DD>
__aicore__ inline void RadiusCsrPrefixVec(RadiusCsrUB<DD> &u, const LocalTensor<float> &src,
                                          const LocalTensor<float> &pre,
                                          const LocalTensor<int32_t> &offT,
                                          const LocalTensor<int32_t> &myT,
                                          const LocalTensor<int32_t> &totT, int32_t C) {
    const int32_t c8 = (C + 7) & ~7;
    const uint32_t n8 = (uint32_t)c8;
    LocalTensor<float> A = u.ppx, B = u.ppy, E = u.ppz;                    // 乒乓 + 中转
    LocalTensor<int32_t> iA = u.ppj.template ReinterpretCast<int32_t>();   // 字节坡道 4p
    LocalTensor<int32_t> iP = u.tmp.template ReinterpretCast<int32_t>();   // 平移下标
#ifdef RADIUS_PROBE
    RadiusProbeHook(10, 1);
#endif
    Duplicate(A, 0.0f, n8 + 8u);                        // 含哨兵 A[c8] = 0
    PipeBarrier<PIPE_V>();
    Adds(A, src, 0.0f, n8);
    for (int32_t j = 0; j < 8; ++j) { iA.SetValue((uint32_t)j, j * 4); }
    PipeBarrier<PIPE_ALL>();                            // S 写坡道 -> V 读
    for (int32_t sp = 8; sp < c8; sp <<= 1) {           // 倍长造坡道
        const int32_t rn = ((c8 - sp) < sp) ? (c8 - sp) : sp;
        Adds(iA[(uint32_t)sp], iA[0], (int32_t)(sp * 4), (uint32_t)rn);
        PipeBarrier<PIPE_V>();
    }
    for (int32_t s = 1; s <= 4; s <<= 1) {              // 段内 8 lane
        Adds(iP, iA, (int32_t)(-4 * s), n8);
        PipeBarrier<PIPE_V>();
        for (int32_t p = 0; p < s; ++p) { iP.SetValue((uint32_t)p, (int32_t)(c8 * 4)); }
        PipeBarrier<PIPE_ALL>();                        // S 改下标 -> V `Gather`
        Gather(B, A, iP.template ReinterpretCast<uint32_t>(), 0u, n8);
        PipeBarrier<PIPE_ALL>();
        Add(A, A, B, n8);
        PipeBarrier<PIPE_V>();
    }
    for (int32_t s = 8; s < c8; s <<= 1) {              // 段间：乒乓
        Adds(B, A, 0.0f, (uint32_t)s);
        PipeBarrier<PIPE_V>();
        Add(B[(uint32_t)s], A[(uint32_t)s], A[0], (uint32_t)(c8 - s));
        PipeBarrier<PIPE_V>();
        Adds(A, B, 0.0f, n8);
        PipeBarrier<PIPE_V>();
    }
    Sub(E, A, src, n8);                                 // 含项 -> 不含项
    PipeBarrier<PIPE_V>();
    Cast(offT, E, RoundMode::CAST_ROUND, C);
    PipeBarrier<PIPE_V>();
    Add(E, E, pre, n8);
    PipeBarrier<PIPE_V>();
    Cast(myT, E, RoundMode::CAST_ROUND, C);
    Cast(totT, src, RoundMode::CAST_ROUND, C);
    PipeBarrier<PIPE_ALL>();                            // V 写 A -> S 读表尾
    offT.SetValue((uint32_t)C, (int32_t)A.GetValue((uint32_t)(C - 1)));
}

'''
print("old block bytes =", len(t[i:j].encode("utf-8")), " new bytes =", len(NEW.encode("utf-8")))
t = t[:i] + NEW + t[j:]
io.open(p, "w", encoding="utf-8", newline="").write(t)
print("written", len(t.encode("utf-8")))
sys.exit(0)
