# -*- coding: utf-8 -*-
"""收尾修补：把 v2147 `RadiusC6Ub2DGrid` 的 ④ 阶段换成**正确**的区间掩码稳定分带，
并加一道摊销闸。见 ops/radius/v2147-c6-ub2d/NOTES.md §4。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')
P = 'ops/radius/v2147-c6-ub2d/op_kernel/radius.cpp'
t = io.open(P, encoding='utf-8').read()

A0 = '    //   ===== \u2463 稳定分带'
A1 = '        PipeBarrier<PIPE_ALL>();\n    }\n\n    //   ===== \u2464 健康闸'
i0 = t.index(A0)
i1 = t.index(A1)

NEW = '''    //   ===== \u2463 稳定分带：逐带「**区间**掩码（下限 GE \u2227 上限 LT）」压实到 ordD =====
    //   \U0001f534 收尾修的两处（详见 NOTES.md \u00a74）：
    //     (a) **源区间必须是全量 [0, alN)**。带 b 的成员资格是**值域**条件（thrA[b-1] <= y < thrA[b]），
    //         与下标无关；拿「目标游标 p」当源游标 ⇒ 下标 < p 但 y 落在本带的点被整批漏掉
    //         ⇒ 少写输出槽 ⇒ 与 golden 必 DIFF。故每带都扫全量，代价由 \u2462b 的摊销闸兜住。
    //     (b) 压实游标每过一个**分块边界**都要补到 8 lane（`RadiusUbDirect` L2137-2142 的同一纪律）。
    //         否则第二块 `GatherMask` 的 dst 基址 = (p+got)*4 B 不是 32 B 对齐 ⇒ 真机 507035；
    //         本机 hostsim 无对齐规则，会 100% 全绿（AGENTS \u00a74 第 1 条）。
    //   填充 lane 的值 = `SENT`（= 4*alN）⇒ 查询期取到 `c0[alN] = GRID_FAR` ⇒ 永不命中 ⇒ 语义为零。
    {
        const int32_t SENT = (int32_t)(alN * 4u);
        int32_t p = 0;
        for (int32_t b = 0; b < gy; ++b) {
            bsA[b] = p;
            const bool last = (b + 1 >= gy);       // 末带 = `y >= thrA[gy-2]`（上界 = +inf）
            int32_t done = 0;
            int32_t got  = 0;
            while (done < (int32_t)alN) {
                const int32_t lim  = (((int32_t)alN - done) < 4096) ? ((int32_t)alN - done) : 4096;
                const uint32_t lim8 = (uint32_t)((lim + 7) & ~7);
                //  掩码 = [thrA[b-1], thrA[b]) ∩ [0, alN)；两半各 512 B（4096 lane \u00d7 1 bit \u00f7 8）
                if (b == 0) {
                    CompareScalar(mkHi, c1[(uint32_t)done], thrA[0], CMPMODE::LT, lim8);
                } else {
                    CompareScalar(mkHi, c1[(uint32_t)done], thrA[b - 1], CMPMODE::GE, lim8);
                    if (!last) {
                        CompareScalar(mkLo, c1[(uint32_t)done], thrA[b], CMPMODE::LT, lim8);
                        And(mkHi, mkHi, mkLo, (int32_t)(lim8 >> 3));   // uint8 掩码按**字节**与
                    }
                }
                PipeBarrier<PIPE_V>();
                uint64_t selv = 0;
                GatherMask(ordD[(uint32_t)(p + got)], ordS[(uint32_t)done], mkHiU, true, lim8,
                           {1, 1, 0, 0}, selv);
                PipeBarrier<PIPE_ALL>();
                int32_t nd = (int32_t)selv;
                if (nd < 0) { nd = 0; }
                if (nd > lim) { nd = lim; }        // 丢 `[lim, lim8)` 的越界填充 lane（末带下界是 +inf 侧的 GRID_FAR）
                const int32_t ge = got + nd;
                got = (ge + 7) & ~7;               // (b) 分块边界补 8 lane
                for (int32_t t2 = ge; t2 < got; ++t2) { ordD.SetValue((uint32_t)(p + t2), SENT); }
                done += (int32_t)lim8;
            }
            bcA[b] = got;                          // 含填充项（SENT \u21d2 永不命中）
            p += got;
        }
'''

t = t[:i0] + NEW + t[i1:]

# ---- 摊销闸：插在 bandH 校验之后 ----
G0 = '    const float bandH = spanY / (float)gy;\n    if (!(bandH > a.r * 1.02f)) { return false; }\n'
G1 = G0 + '''
    //   ===== \u2462b 摊销闸（**收尾新增**）：建表每带要扫全量 ⇒ 代价 `3 \u00d7 gy \u00d7 n` 条 lane，
    //   每查询只省 `n - 3\u00b7min(n/gy, SQ)` 条 lane \u21d2 只有每核查询数 `nq` 够大才划算。
    //   比值 4 \u2248 `距离链 lane / 分带 lane` 的单价比（0.64 / 0.156，AGENTS \u00a70.1）\u2014\u2014`[UNVERIFIED]` 模型数，
    //   反证判据见 NOTES.md \u00a75；闸只依赖 `(n, m, k, bn)`（各核同值）\u21d2 不会造成核间分歧。
    {
        const int64_t scan3 = 3 * (int64_t)((n / (int64_t)gy) < (int64_t)SQ ? (n / (int64_t)gy) : (int64_t)SQ);
        const int64_t saved = nq * (n - scan3) * 4;
        const int64_t cost  = (int64_t)gy * 3 * n;
        if (saved <= cost) { return false; }
    }
'''
assert t.count(G0) == 1
t = t.replace(G0, G1)

io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
raw = io.open(P, 'rb').read()
print('bytes =', len(raw), ' CRLF =', raw.count(b'\r\n'))
print('lines =', t.count('\n'))
