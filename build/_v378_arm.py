# -*- coding: utf-8 -*-
"""v378-x0cut2 的第三处改动：在 v377 的 DD==3 臂之后，追加一条**同构**的 DD==2 臂。

唯一变量：把已过的 DD==3 快路扩到 DD==2。
不新引入任何原语形态 —— 与 DD==3 臂逐句同构，只少一个通道（2 次 Gather、链 6 个算子）。

用法： python -B build\_v378_arm.py
"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')
P = r'D:\cann_gcc_2026_mfg\ops\radius\v378-x0cut2\op_kernel\radius.cpp'

t = io.open(P, encoding='utf-8', newline='').read()

anchor = (
    '                    continue;   // \u672c\u67e5\u8be2\u5728\u672c\u5757\u5185\u7684\u6d3b\u5e72\u5b8c\u4e86'
    '\uff08cw == 0 \u65f6\u672c\u6765\u5c31\u96f6\u547d\u4e2d\uff09\n'
    '                }\n'
    '#endif\n'
)
assert t.count(anchor) == 1, ('锚点匹配 %d 次' % t.count(anchor))

arm = '''                }

                // ===== [v378 \u00b7 本炮唯一变量] \u540c\u4e00\u6761 x0 \u9884\u7b5b + \u538b\u5b9e\uff0c\u6269\u5230 DD == 2 =====
                // \u4e0e\u4e0a\u9762 DD == 3 \u81c2**\u9010\u53e5\u540c\u6784**\uff1a\u53ea\u5c11\u4e00\u4e2a\u901a\u9053\uff082 \u6b21 Gather \u800c\u4e0d\u662f 3 \u6b21\uff0c
                //   \u94fe 6 \u4e2a\u7b97\u5b50\u800c\u4e0d\u662f 9 \u4e2a\uff09\u21d2 \u6ca1\u6709\u5f15\u5165\u4efb\u4f55\u65b0\u539f\u8bed\u5f62\u6001\uff0c\u53ea\u6709 count \u4e0e\u6b21\u6570\u7684\u5dee\u522b\u3002
                // \u4e3a\u4ec0\u4e48 DD == 2 \u53cd\u800c\u66f4\u503c\uff08v377 \u7684 NOTES \u00a78 \u66fe\u5224"\u7ed3\u6784\u4e0a\u662f\u5e73\u5c40"\uff0c
                //   \u90a3\u662f\u4e00\u4e2a\u9519\u7684\u53e3\u7b97\uff0c\u4e24\u5904\u90fd\u9519\uff09\uff1a
                //   \u2460 \u51e0\u4f55\uff1a\u540c (K,n) \u4e0b rho2 = (K/(pi*n))^(1/2)\u3001rho3 = (3K/(4pi*n))^(1/3)
                //      \u21d2 rho2/rho3 = 0.255\uff08K/n = 4.88e-4\uff09\u21d2 \u7a97\u53e3 2*rho2 = 2.49% \u800c D=3 \u662f 9.76%
                //      \u21d2 \u538b\u5b9e\u540e\u53ea\u6709 ~51 lane\uff081 repeat\uff09\uff0cD=3 \u662f ~200 lane\uff084 repeats\uff09\u3002
                //   \u2461 \u53e3\u7b97\uff1a\u63a9\u7801\u6210\u672c\u4e24\u8005\u4e00\u6837\uff083 \u7b97\u5b50 x 32 = 96\uff09\uff0c\u4f46 DD==2 \u7684\u94fe\u53ea\u6709
                //      6 \u7b97\u5b50 = 192 \u21d2 \u7701 192-6 = 186\uff0c\u4ed8 96 + 2G + ~10 \u21d2 **G < 40 \u5c31\u8d5a**\u3002
                // \u9010\u4f4d\u53ef\u8bc1\u6027\uff1a\u4e0e v377 \u5b8c\u5168\u76f8\u540c\u7684\u4e09\u6761\uff08\u8d85\u96c6 / \u6309\u6e90 lane \u5347\u5e8f / \u5c3e\u90e8\u5b88\u536b\uff09\uff1b
                //   mask \u7684 fl((x0-y0)^2) \u4e0e\u672c\u6bb5\u94fe\u5934\u4e24\u6b65**\u9010\u4f4d\u540c\u5f62**\uff08\u540c yy0\u3001\u540c a.r2\uff09\u3002
                if (DD == 2) {
                    Adds(tt, c0, -yy0, al);
                    Mul(tt, tt, tt, al);
                    CompareScalar(mk8, tt, a.r2, CMPMODE::LE, al);
                    PipeBarrier<PIPE_V>();
                    uint64_t s0 = 0;
                    GatherMask(pof.ReinterpretCast<int32_t>(), ix.ReinterpretCast<int32_t>(),
                               mk8.ReinterpretCast<uint32_t>(), true, nvu, {1, 1, 0, 0}, s0);
                    uint32_t cw = (uint32_t)s0;
                    if (cw > nvu) { cw = nvu; }
                    if (cw > 0u) {
                        const uint32_t cw8 = (uint32_t)(((cw + 7u) / 8u) * 8u);
                        PipeBarrier<PIPE_V>();
                        Gather(pc0, raw, pof, 0u, cw8);
                        Gather(pc1, raw, pof, 4u, cw8);
                        const uint32_t aw = (uint32_t)(((cw8 + 63u) / 64u) * 64u);
                        Adds(d2, pc0, -yy0, aw);
                        Mul(d2, d2, d2, aw);
                        Adds(tt, pc1, -yy1, aw);
                        Mul(tt, tt, tt, aw);
                        Add(d2, d2, tt, aw);
                        PipeBarrier<PIPE_V>();
                        CompareScalar(mk8, d2, a.r2, CMPMODE::LE, aw);
                        PipeBarrier<PIPE_V>();
                        uint64_t s1 = 0;
                        GatherMask(sel, ixs, mk8.ReinterpretCast<uint32_t>(), true, aw, {1, 1, 0, 0}, s1);
                        PipeBarrier<PIPE_ALL>();
                        int64_t cntq = (int64_t)qct.GetValue((uint32_t)q);
                        int64_t nh = (int64_t)s1;
                        if (nh > (int64_t)NB) { nh = (int64_t)NB; }
                        for (int64_t r = 0; r < nh && cntq < kk; ++r) {
                            const uint32_t i2 = (uint32_t)sel.GetValue((uint32_t)r);
                            if (i2 >= cw) { continue; }
                            const int64_t g = nbase + (int64_t)(pof.GetValue(i2) / (uint32_t)(DD * 4));
                            if (!(a.ignSame && g == qbase + q)) {
                                RadiusPut(a.o0, a.o1, (qbase + q) * kk + cntq, qbase + q, g, a0, b0, a1, b1);
                                ++cntq;
                            }
                        }
                        qct.SetValue((uint32_t)q, (uint32_t)cntq);
                        if (cntq >= kk) { qfl.SetValue((uint32_t)q, 1u); --remain; }
                    }
                    continue;
                }
#endif
'''

t = t.replace(anchor, arm)
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('DD==2 臂已插入；文件 %d 字符' % len(t))
