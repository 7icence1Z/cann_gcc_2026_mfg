# -*- coding: utf-8 -*-
"""v1780 临时探针：在 xstrip 路插入 printf 观测点（用完必须回滚）。"""
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
PKG = r"D:\cann_gcc_2026_mfg\ops\radius\v1780-c4-xstrip-sort\op_kernel\radius.cpp"
CLEAN = r"D:\cann_gcc_2026_mfg\build\tmp_v1780_kernel_clean.cpp"

with io.open(PKG, "r", encoding="utf-8", newline="") as f:
    src = f.read()
with io.open(CLEAN, "w", encoding="utf-8", newline="\n") as f:
    f.write(src)
print("backup written, bytes:", len(src))

A1 = """    PipeBarrier<PIPE_ALL>();

    // ---- \u2464 \u9010\u67e5\u8be2"""
assert src.count(A1) == 1, src.count(A1)

DBG1 = """    PipeBarrier<PIPE_ALL>();
    static int g_xsdbg = 0;
    if (g_xsdbg < 2) {
        ++g_xsdbg;
        printf("[XS] used=%d nq=%d bx0=%.9g bx1=%.9g x0=%.9g x1=%.9g invW=%.9g off:", used, nq, bx0, bx1, x0, x1, invW);
        for (int b = 0; b <= XS_N; ++b) { printf(" %d", off[b]); }
        printf("\\n");
        for (int j = 0; j < 8; ++j) {
            printf("  j=%d sx=%.9g sy=%.9g sid=%d\\n", j, sxA.GetValue((uint32_t)j),
                   syA.GetValue((uint32_t)j), sidI.GetValue((uint32_t)j));
        }
        printf("  cand0: x=%.9g y=%.9g id=%d\\n", u.packed(0).GetValue(0),
               u.packed(1).GetValue(0), u.packed(3).ReinterpretCast<int32_t>().GetValue(0));
    }

    // ---- \u2464 \u9010\u67e5\u8be2"""
src = src.replace(A1, DBG1)

A2 = """            const int nhh = (int)nh;"""
assert src.count(A2) == 1
DBG2 = """            const int nhh = (int)nh;
            if (g_xsdbg < 6) {
                ++g_xsdbg;
                printf("[Q] q=%d qx=%.9g qy=%.9g tlo=%.9g thi=%.9g bLo=%d bHi=%d L=%d R0=%d wlen=%d nh=%d firstid=%d\\n",
                       q, qx, qy, tlo, thi, bLo, hiB, L, R0, wlen, nhh,
                       u.hits.GetValue(0));
            }"""
src = src.replace(A2, DBG2)

with io.open(PKG, "w", encoding="utf-8", newline="\n") as f:
    f.write(src)
print("probe patched, bytes:", len(src))
