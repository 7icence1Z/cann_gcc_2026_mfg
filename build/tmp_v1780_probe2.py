# -*- coding: utf-8 -*-
"""临时探针：把 printf 打进包的 XStrip（之后用 splice2 还原）。"""
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
P = r'ops\radius\v1780-c4-xstrip-sort\op_kernel\radius.cpp'
t = io.open(P, encoding='utf-8', newline='').read()

A_ANCHOR = '    // ---- \u2465 \u9010\u67e5\u8be2\uff1a\u6761\u5e26\u7a97\u53e3\u590d\u6838'
A = '''    if (g_xsdbg < 2) {
        ++g_xsdbg;
        printf("[XS] used=%d nq=%d bx0=%.6f bx1=%.6f x0=%.6f invW=%.8f al=%d\\n",
               used, nq, bx0, bx1, x0, invW, al);
        printf("[OFF]");
        for (int b = 0; b <= XS_N; ++b) { printf(" %d", off[b]); }
        printf("\\n");
        for (int b = 0; b < XS_N; ++b) {
            const int pa = off[b];
            if (pa < off[b+1]) {
                printf("[B%02d] [%d,%d) n=%d first=(%.3f,%.3f,%d) last=(%.3f,%.3f,%d)\\n",
                       b, off[b], off[b+1], off[b+1]-off[b],
                       sxA.GetValue((uint32_t)pa), syA.GetValue((uint32_t)pa), (int)sidA.GetValue((uint32_t)pa),
                       sxA.GetValue((uint32_t)(off[b+1]-1)), syA.GetValue((uint32_t)(off[b+1]-1)),
                       (int)sidA.GetValue((uint32_t)(off[b+1]-1)));
            } else { printf("[B%02d] [%d,%d) EMPTY\\n", b, off[b], off[b+1]); }
        }
    }
'''
B_ANCHOR = '            const int nhh = (int)nh;'
B = '''            const int nhh = (int)nh;
            if (g_xsq < 8) {
                ++g_xsq;
                printf("[Q] q=%d qx=%.4f qy=%.4f tlo=%.4f thi=%.4f bLo=%d bHi=%d L=%d R0=%d wlen=%d nh=%d\\n",
                       q, qx, qy, tlo, thi, bLo, hiB, L, R0, wlen, nhh);
                for (int j = 0; j < nhh && j < 6; ++j) {
                    printf("    hit%d a=%d id=%d sx=%.3f sy=%.3f d2=%.3f\\n", j, L+j,
                           (int)sidA.GetValue((uint32_t)(L+j)), sxA.GetValue((uint32_t)(L+j)),
                           syA.GetValue((uint32_t)(L+j)), u.dist.GetValue((uint32_t)j));
                }
            }
'''
assert t.count(A_ANCHOR) == 1, t.count(A_ANCHOR)
assert t.count(B_ANCHOR) == 1, t.count(B_ANCHOR)
t = t.replace(A_ANCHOR, A + A_ANCHOR)
t = t.replace(B_ANCHOR, B)
# 静态计数器声明
D_ANCHOR = 'template<int DD>\n__aicore__ inline int RadiusCellXStrip('
D = 'static int g_xsdbg = 0;\nstatic int g_xsq = 0;\n\n'
assert t.count(D_ANCHOR) == 1
t = t.replace(D_ANCHOR, D + D_ANCHOR)
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('patched', len(t))
