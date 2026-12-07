# -*- coding: utf-8 -*-
"""v2153-c6-true2d 注入器 v2（修 lead 抓的 3 个 bug）。
Bug1: 空槽 rowI 必须 -1（基线只在 kk 全满时才让 rowI=qi，见 L3440/L3445 vs L3449/L3486）
Bug2: 32B 对齐 + calCount 64 倍数 + 窗口外 lane 毒化（基线自己的 idiom，见 L5082-L5091）
Bug3: 不再在 nsel>=kk32 回退；gate 改成按「基线预计扫多少块」判，允许命中 >= K
"""
import io, os, shutil, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2136-c2-thin-unlock')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2153-c6-true2d')
NOTES = os.path.join(DST, 'NOTES.md')

keep_notes = io.open(NOTES, encoding='utf-8').read() if os.path.isfile(NOTES) else None
if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

K = os.path.join(DST, 'op_kernel', 'radius.cpp')
txt = io.open(K, encoding='utf-8', newline='').read()

BUILD = r'''
    // ===================================================================================
    //   [v2153 - 唯一变量] c6 真 2D UB 网格臂（内嵌：载入 c0/c1 之后、查询组循环之前）
    //   覆盖域完整继承 RadiusUbDirect（DD==2 && !FP16 && !seg && bx==1 && by==1 &&
    //   !ignSame && n in [512,8192] && kk in [1,31] && (kk&7)!=0）。
    //   任一门槛不满足 => g2d = 0 => 原主循环逐字节不变（零额外代价）。
    // ===================================================================================
    const int32_t uGPID = 99456;                       // = uRAW，载入期后空闲（32768 B，允许 512 溢出到 uIXC）
    const int32_t uG2D  = 99456 + ((int32_t)alN + 512) * 4;   // 工作区基址（动态，<= 134272）
    LocalTensor<int32_t>  gpid4 (TPosition::VECCALC, uGPID, alN + 512u);
    LocalTensor<uint32_t> gpid4U = gpid4.template ReinterpretCast<uint32_t>();
    LocalTensor<int32_t>  gcur  (TPosition::VECCALC, uG2D         , 260);
    LocalTensor<int32_t>  gcnt  (TPosition::VECCALC, uG2D +  1024 , 260);
    LocalTensor<float>    gpx   (TPosition::VECCALC, uG2D +  2048 , 512);   // 也当 GatherMask 的对齐 dst（gsel）
    LocalTensor<int32_t>  gsel  = gpx.template ReinterpretCast<int32_t>();
    LocalTensor<float>    gpy   (TPosition::VECCALC, uG2D +  4096 , 512);
    LocalTensor<float>    gd2v  (TPosition::VECCALC, uG2D +  6144 , 512);
    LocalTensor<uint8_t>  gmkr  (TPosition::VECCALC, uG2D +  8192 , 64u);
    LocalTensor<uint32_t> gmku  = gmkr.template ReinterpretCast<uint32_t>();
    LocalTensor<int32_t>  ghb   (TPosition::VECCALC, uG2D +  8256 , 576);
    LocalTensor<int32_t>  gbin  (TPosition::VECCALC, uG2D +  8256 + 2304, 768);
    LocalTensor<int32_t>  grow  (TPosition::VECCALC, uG2D +  8256 + 2304 + 3072, 32);
    LocalTensor<int32_t>  gbc   (TPosition::VECCALC, uG2D +  8256 + 2304 + 3072 + 128, 20);
    static_assert(99456 + 8192 * 4 + 512 * 4 + 8256 + 2304 + 3072 + 128 + 80 <= 148608,
                  "v2153 g2d UB budget violated (working area must stay below uT0)");

    bool    g2d  = false;
    int32_t gNX  = 1, gNY = 1;
    float   gBnX = 0.0f, gBnY = 0.0f, gIvX = 0.0f, gIvY = 0.0f;
    {
        // ---- T1 精确 bbox（c0/c1 已在 UB；n <= 8192）。
        //      bbox 一旦偏小，右侧越界点被钳进末格而查询仍在中间格 => 3x3 邻域漏配对；
        //      偏大安全但采样必偏小 => 这一遍不能省。
        float bx0 = GRID_FAR, bx1 = -GRID_FAR, by0 = GRID_FAR, by1 = -GRID_FAR;
        for (int64_t j = 0; j < n; ++j) {
            const float xv = c0.GetValue((uint32_t)j);
            const float yv = c1.GetValue((uint32_t)j);
            if (xv < bx0) { bx0 = xv; }
            if (xv > bx1) { bx1 = xv; }
            if (yv < by0) { by0 = yv; }
            if (yv > by1) { by1 = yv; }
        }
        const float spx = bx1 - bx0;
        const float spy = by1 - by0;
        // ---- T2 真 2D 网格参数（3r 门 + 16x16 上限；w = span/g >= r 恒成立）
        if (spx > 3.0f * a.r && spy > 3.0f * a.r) {
            int32_t gx = (int32_t)(spx / a.r);
            int32_t gy = (int32_t)(spy / a.r);
            if (gx > 16) { gx = 16; }
            if (gy > 16) { gy = 16; }
            if (gx < 1) { gx = 1; }
            if (gy < 1) { gy = 1; }
            const int32_t nc = gx * gy;
            if (nc >= 16) {
                const float av9 = 9.0f * (float)n / (float)nc;
                int32_t bc = 1;                                     // 3x3 邻域要扫的 512 块数
                {
                    const float t9 = av9 - 1.0f;
                    if (t9 > 0.0f) { bc += (int32_t)(t9 / 512.0f); }
                    if (bc > nu) { bc = nu; }
                }
                // 每查询命中数估计（均匀假设）
                const float hEst = 3.14159265f * a.r * a.r * (float)n / (spx * spy);
                // 基线预计扫多少点：命中密度按 2x 悲观（防聚集）=> 只会高估基线成本，不会低估
                const float hPess = (hEst > 0.5f) ? (hEst + hEst) : 1.0f;
                const float scanPts = (float)kk32 * (float)n / hPess;
                int32_t blkBase = 1;
                {
                    if (scanPts > 512.0f) { blkBase = (int32_t)(scanPts / 512.0f) + 1; }
                    if (blkBase > nu) { blkBase = nu; }
                }
                const bool capOK = (hEst <= 400.0f);                // 命中必须装进 576 槽窗口
                const int32_t sv = blkBase - bc;                    // 省下的块数
                const bool worth = capOK && (sv >= 2) &&
                    ((int64_t)nq * (int64_t)sv * 480 >= (int64_t)n * 164);
                if (worth) {
                    const float ivx = (float)gx / (spx * 1.0001f + 1.0e-6f);
                    const float ivy = (float)gy / (spy * 1.0001f + 1.0e-6f);
                    // 尾部保护区：Gather 会读到 baseA+padCnt <= alN+512 的偏移，必须先填成合法偏移
                    for (int32_t u = (int32_t)n; u < (int32_t)alN + 512; ++u) { gpid4.SetValue((uint32_t)u, 0); }
                    PipeBarrier<PIPE_ALL>();
                    // ---- T3 UB CSR：计数
                    for (int32_t c = 0; c <= nc; ++c) { gcnt.SetValue((uint32_t)c, 0); }
                    PipeBarrier<PIPE_ALL>();
                    for (int64_t j = 0; j < n; ++j) {
                        const float xv = c0.GetValue((uint32_t)j);
                        const float yv = c1.GetValue((uint32_t)j);
                        int32_t ix = (int32_t)((xv - bx0) * ivx);
                        int32_t iy = (int32_t)((yv - by0) * ivy);
                        if (ix < 0) { ix = 0; }
                        if (ix >= gx) { ix = gx - 1; }
                        if (iy < 0) { iy = 0; }
                        if (iy >= gy) { iy = gy - 1; }
                        const int32_t cid = iy * gx + ix;
                        gcnt.SetValue((uint32_t)cid, gcnt.GetValue((uint32_t)cid) + 1);
                    }
                    // ---- 前缀和
                    int32_t accs = 0;
                    for (int32_t c = 0; c < nc; ++c) {
                        const int32_t v = gcnt.GetValue((uint32_t)c);
                        gcnt.SetValue((uint32_t)c, accs);
                        accs += v;
                    }
                    gcnt.SetValue((uint32_t)nc, accs);
                    for (int32_t c = 0; c <= nc; ++c) { gcur.SetValue((uint32_t)c, gcnt.GetValue((uint32_t)c)); }
                    PipeBarrier<PIPE_ALL>();
                    // ---- 散射（j 升序 => 每格内点号升序）；存 id*4 当 Gather 字节偏移表
                    for (int64_t j = 0; j < n; ++j) {
                        const float xv = c0.GetValue((uint32_t)j);
                        const float yv = c1.GetValue((uint32_t)j);
                        int32_t ix = (int32_t)((xv - bx0) * ivx);
                        int32_t iy = (int32_t)((yv - by0) * ivy);
                        if (ix < 0) { ix = 0; }
                        if (ix >= gx) { ix = gx - 1; }
                        if (iy < 0) { iy = 0; }
                        if (iy >= gy) { iy = gy - 1; }
                        const int32_t cid = iy * gx + ix;
                        const int32_t pp = gcur.GetValue((uint32_t)cid);
                        gcur.SetValue((uint32_t)cid, pp + 1);
                        gpid4.SetValue((uint32_t)pp, (int32_t)(j * 4));
                    }
                    PipeBarrier<PIPE_ALL>();
                    g2d = true; gNX = gx; gNY = gy; gBnX = bx0; gBnY = by0; gIvX = ivx; gIvY = ivy;
                }
            }
        }
    }
'''

SCAN = r'''            // ---- T4/T5 3x3 邻域按 3 个连续 y-row 段向量扫描 + 严格 first-K ----
            //   对齐纪律（Ascend 910B）：Gather 偏移表基址 / GatherMask dst 必须 32 B（8 int32）
            //   对齐；向量 op 的 calCount 必须 64 的倍数，且窗口外的 lane 必须毒化成 +1e30
            //   （否则尾块按真实 UB 值算出伪命中 —— 基线在 L5082-L5091 就是这么做的）。
            PipeBarrier<PIPE_ALL>();
            for (int64_t qq = 0; qq < gn; ++qq) {
                const int64_t qi2  = qg + qq;
                const uint32_t rof2 = (uint32_t)(qq * kpad);
                const float yy0 = yi.GetValue((uint32_t)(qq * DD));
                const float yy1 = yi.GetValue((uint32_t)(qq * DD + 1));
                int32_t qix = (int32_t)((yy0 - gBnX) * gIvX);
                int32_t qiy = (int32_t)((yy1 - gBnY) * gIvY);
                if (qix < 0) { qix = 0; }
                if (qix >= gNX) { qix = gNX - 1; }
                if (qiy < 0) { qiy = 0; }
                if (qiy >= gNY) { qiy = gNY - 1; }
                bool ovf = false;
                int32_t nsel = 0;
                for (int32_t dy = -1; dy <= 1; ++dy) {
                    const int32_t ry = qiy + dy;
                    if (ry < 0 || ry >= gNY) { continue; }
                    int32_t lx = qix - 1;
                    int32_t rx = qix + 1;
                    if (lx < 0) { lx = 0; }
                    if (rx >= gNX) { rx = gNX - 1; }
                    const int64_t s0 = (int64_t)gcnt.GetValue((uint32_t)(ry * gNX + lx));
                    const int64_t s1 = (int64_t)gcnt.GetValue((uint32_t)(ry * gNX + rx + 1));
                    for (int64_t base = s0; base < s1; base += 384) {
                        const int64_t left = s1 - base;
                        const uint32_t cnt = (uint32_t)((left < 384) ? left : 384);
                        const uint32_t baseA = (uint32_t)base & ~7u;              // 8 int32 = 32 B
                        const uint32_t skip  = (uint32_t)base - baseA;            // 0..7
                        const uint32_t padCnt = (skip + cnt + 63u) & ~63u;        // 64 的倍数, <= 448
                        if (nsel + (int32_t)padCnt > 576) { ovf = true; break; }
                        Gather(gpx, c0, gpid4U[baseA], 0u, padCnt);
                        Gather(gpy, c1, gpid4U[baseA], 0u, padCnt);
                        PipeBarrier<PIPE_V>();
                        Adds(gd2v, gpx, -yy0, padCnt);
                        PipeBarrier<PIPE_V>();
                        Mul(gd2v, gd2v, gd2v, padCnt);
                        PipeBarrier<PIPE_V>();
                        Adds(gpy, gpy, -yy1, padCnt);
                        PipeBarrier<PIPE_V>();
                        Mul(gpy, gpy, gpy, padCnt);
                        PipeBarrier<PIPE_V>();
                        Add(gd2v, gd2v, gpy, padCnt);          // gpx 此后空闲 => 给 GatherMask 当对齐 dst
                        // 窗口 [skip, skip+cnt) 之外全部毒化（S 写 -> V 读，必须全序屏障）
                        for (uint32_t u = 0; u < skip; ++u) { gd2v.SetValue(u, 1.0e30f); }
                        for (uint32_t u = skip + cnt; u < padCnt; ++u) { gd2v.SetValue(u, 1.0e30f); }
                        PipeBarrier<PIPE_ALL>();
                        CompareScalar(gmkr, gd2v, a.r2, CMPMODE::LE, padCnt);
                        PipeBarrier<PIPE_V>();
                        uint64_t sv2 = 0;
                        GatherMask(gsel, gpid4[baseA], gmku, true, padCnt, {1, 1, 0, 0}, sv2);
                        PipeBarrier<PIPE_ALL>();
                        for (uint32_t u = 0; u < (uint32_t)sv2; ++u) {
                            ghb.SetValue((uint32_t)(nsel + (int32_t)u), gsel.GetValue(u));
                        }
                        PipeBarrier<PIPE_ALL>();
                        nsel += (int32_t)sv2;
                        if (nsel > 576) { ovf = true; break; }
                    }
                    if (ovf) { break; }
                }
                if (!ovf) {
                    // 按 512 号块计数分桶（nu <= 16，桶容量 48）=> 块升序 x 块内升序 = 全序升序
                    for (int32_t b = 0; b <= nu; ++b) { gbc.SetValue((uint32_t)b, 0); }
                    for (int32_t t = 0; t < nsel; ++t) {
                        const int32_t idv = (int32_t)((uint32_t)ghb.GetValue((uint32_t)t) >> 2);
                        const int32_t blk = idv >> 9;
                        const int32_t bc2 = gbc.GetValue((uint32_t)blk);
                        if (bc2 >= 48) { ovf = true; break; }
                        gbin.SetValue((uint32_t)(blk * 48 + bc2), idv);
                        gbc.SetValue((uint32_t)blk, bc2 + 1);
                    }
                }
                if (!ovf) {
                    Duplicate(grow, (int32_t)-1, (uint32_t)kpad);
                    PipeBarrier<PIPE_V>();
                    int32_t w = 0;
                    for (int32_t blk = 0; blk < nu && w < kk32; ++blk) {
                        const uint32_t bof = (uint32_t)(blk * 48);
                        const int32_t bc3 = gbc.GetValue((uint32_t)blk);
                        for (int32_t u = 1; u < bc3; ++u) {
                            const int32_t v = gbin.GetValue(bof + (uint32_t)u);
                            int32_t p = u - 1;
                            while (p >= 0 && gbin.GetValue(bof + (uint32_t)p) > v) {
                                gbin.SetValue(bof + (uint32_t)(p + 1), gbin.GetValue(bof + (uint32_t)p));
                                --p;
                            }
                            gbin.SetValue(bof + (uint32_t)(p + 1), v);
                        }
                        for (int32_t u = 0; u < bc3 && w < kk32; ++u) {
                            grow.SetValue((uint32_t)w, gbin.GetValue(bof + (uint32_t)u));
                            ++w;
                        }
                    }
                    PipeBarrier<PIPE_ALL>();
                    // [Bug1 修] 空槽必须 (-1,-1)：与基线慢路 L3449-3486 逐字同构
                    Adds(rowJ[rof2], grow, (int32_t)0, (uint32_t)kpad);
                    Duplicate(rowI[rof2], (int32_t)-1, (uint32_t)kpad);
                    PipeBarrier<PIPE_V>();
                    for (int32_t u = 0; u < w; ++u) { rowI.SetValue(rof2 + (uint32_t)u, (int32_t)qi2); }
                    PipeBarrier<PIPE_ALL>();
                    fastMask |= (1u << (uint32_t)qq);     // 本查询已由 2D 臂处理
                }
                // ovf：不置位 => 交回原主循环（原路从零重算，逐位不变）
            }
            PipeBarrier<PIPE_ALL>();
'''

A1 = '''    for (int32_t r = 0; r < GRP; ++r) {
        Duplicate(tmpl[(uint32_t)(r * kpad)], r, (uint32_t)kpad);
    }
    PipeBarrier<PIPE_V>();
'''
A2 = '''        uint32_t fastMask = 0u;
        int64_t qb = 0;
'''
A3 = '''        for (int64_t qq = 0; qq < gn; ++qq) {
            if (((fastMask >> (uint32_t)qq) & 1u) != 0u) { continue; }
'''
for nm, s in (('A1', A1), ('A2', A2), ('A3', A3)):
    assert txt.count(s) == 1, (nm, txt.count(s))

txt = txt.replace(A1, A1 + BUILD, 1)
txt = txt.replace(A2, A2 + '        if (g2d) {\n' + SCAN + '        } else {\n', 1)
txt = txt.replace(A3, '        }\n' + A3, 1)
txt = txt.replace('[v1982 - 模块 M3] UB 直扫臂', '[v1982 - 模块 M3] UB 直扫臂 [v2153 + 真 2D 网格]', 1)

io.open(K, 'w', encoding='utf-8', newline='\n').write(txt)
if keep_notes is not None:
    io.open(NOTES, 'w', encoding='utf-8', newline='\n').write(keep_notes)
d = io.open(K, 'rb').read()
print('bytes=%d CRLF=%d  +%d B vs baseline' % (len(d), d.count(b'\r\n'), len(d) - 314012))
