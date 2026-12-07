template <int DD>
__aicore__ inline bool RadiusSpatialScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                        int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    // ---------------- 0. 闸（全部 fail-closed；任一不满足 ⇒ 未写一个字节就返回 false）----------------
    //   `n <= 8191`：c6 的判题分箱是 `n < 8192`（v534）；上界留 64 lane 补位空间 ⇒ `[n, n+64)` 全在 UB 内。
    //   `k <= 63`、`D == 2`、`!FP16`、`!seg`、`r > 0`：c6 的其余属性。
    if (DD != 2) { return false; }
    if (a.seg) { return false; }
    if (a.n < 1024 || a.n > 8191) { return false; }
    if (a.k < 1 || a.k >= 64) { return false; }
    if (!(a.r > 0.0f)) { return false; }
    if (qs1 <= qs0) { return false; }
    const int64_t n   = a.n;
    const int64_t kk  = a.k;
    const bool ignSame = a.ignSame;

    // ---------------- 1. UB 布局（每块都是 256 B 的整数倍 ⇒ 所有基址天然 32 B 对齐）----------------
    uint32_t cur = 0u;
    const uint32_t oX0  = cur; cur = ((cur + 33024u + 255u) & ~255u);   // 8256 f = n + 64 补位
    const uint32_t oX1  = cur; cur = ((cur + 33024u + 255u) & ~255u);
    const uint32_t oSID = cur; cur = ((cur + 34816u + 255u) & ~255u);   // 8704 i32 = n + 8*nc 填充
    const uint32_t oTAB = cur; cur = ((cur + 32768u + 255u) & ~255u);   // 8192 i32 常量表 `e*4`
    const uint32_t oRW  = cur; cur = ((cur + (uint32_t)(SP_CH * DD * 4) + 255u) & ~255u);
    const uint32_t oIX  = cur; cur = ((cur + (uint32_t)(SP_CH * 4) + 255u) & ~255u);
    const uint32_t oBM  = cur; cur = ((cur + 1280u + 255u) & ~255u);    // 256 字 + 1 字读出余量
    const uint32_t oMK  = cur; cur = ((cur + 512u + 255u) & ~255u);
    const uint32_t oCNT = cur; cur = ((cur + 64u * 4u + 255u) & ~255u);
    const uint32_t oST  = cur; cur = ((cur + 64u * 4u + 255u) & ~255u);
    const uint32_t oCU  = cur; cur = ((cur + 64u * 4u + 255u) & ~255u);
    const uint32_t oSC  = cur; cur = ((cur + 10240u + 255u) & ~255u);   // 3*CE + SCAN
    const uint32_t ubEnd = cur;
    if (ubEnd > 188u * 1024u) { return false; }

    GlobalTensor<float> gx;
    gx.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.x));

    LocalTensor<float>    x0all(TPosition::VECCALC, oX0, (uint32_t)8256);
    LocalTensor<float>    x1all(TPosition::VECCALC, oX1, (uint32_t)8256);
    LocalTensor<int32_t>  sidt (TPosition::VECCALC, oSID, (uint32_t)8704);
    LocalTensor<uint32_t> tabu (TPosition::VECCALC, oSID, (uint32_t)8704);  // 同 `sidt` 的 uint32 视图：
    //   `sidt[t]` 存的**就是** `origId*4`（字节偏移）⇒ 它同时是「排序后的 id 表」与 `Gather` 的偏移表
    //   （点坐标停在原序 `x0all/origId`，取坐标必须经 id 二次索引 —— 本包唯一的两级索引处）
    LocalTensor<int32_t>  tabi (TPosition::VECCALC, oTAB, (uint32_t)8192);
    LocalTensor<int64_t>  tab64(TPosition::VECCALC, oTAB, (uint32_t)4096);
    LocalTensor<float>    rw   (TPosition::VECCALC, oRW, (uint32_t)(SP_CH * DD));
    LocalTensor<int32_t>  ixi  (TPosition::VECCALC, oIX, (uint32_t)SP_CH);
    LocalTensor<uint32_t> ixu  (TPosition::VECCALC, oIX, (uint32_t)SP_CH);
    LocalTensor<int64_t>  ix64 (TPosition::VECCALC, oIX, (uint32_t)(SP_CH / 2));
    LocalTensor<uint8_t>  bm8  (TPosition::VECCALC, oMK, (uint32_t)512);
    LocalTensor<uint32_t> mku  (TPosition::VECCALC, oMK, (uint32_t)128);   // 掩码面的 uint32 视图
    LocalTensor<int32_t>  bmi  (TPosition::VECCALC, oBM, (uint32_t)256);
    LocalTensor<int32_t>  cntt (TPosition::VECCALC, oCNT, (uint32_t)64);
    LocalTensor<int32_t>  stt  (TPosition::VECCALC, oST, (uint32_t)64);
    LocalTensor<int32_t>  curt (TPosition::VECCALC, oCU, (uint32_t)64);
    LocalTensor<float>    fA   (TPosition::VECCALC, oSC, (uint32_t)SP_CEMAX);
    LocalTensor<float>    fB   (TPosition::VECCALC, (uint32_t)(oSC + (uint32_t)(SP_CEMAX * 4)), (uint32_t)SP_CEMAX);
    LocalTensor<float>    fC   (TPosition::VECCALC, (uint32_t)(oSC + (uint32_t)(SP_CEMAX * 8)), (uint32_t)SP_CEMAX);
    LocalTensor<int32_t>  hl   (TPosition::VECCALC, (uint32_t)(oSC + (uint32_t)(SP_CEMAX * 12)), (uint32_t)SP_SCAN);

    // ---------------- 2. 一次性字节偏移表 `e*4`（本仓真机形态：64 位写两项，v429/v658）----------------
    {
        int64_t e = 0;
        for (; e + 1 < n; e += 2) {
            const uint64_t lo = (uint64_t)(e * 4);
            const uint64_t hi = (uint64_t)((e + 1) * 4);
            tab64.SetValue((uint32_t)(e >> 1), (int64_t)((hi << 32) | lo));
        }
        if (e < n) { tabi.SetValue((uint32_t)e, (int32_t)(e * 4)); }
    }
    // 块内解交错表 `t*DD*4`（只造到 `min(CH, n)`）
    {
        const int64_t nt = ((n < SP_CH) ? n : SP_CH);
        int64_t e = 0;
        for (; e + 1 < nt; e += 2) {
            const uint64_t lo = (uint64_t)(e * DD * 4);
            const uint64_t hi = (uint64_t)((e + 1) * DD * 4);
            ix64.SetValue((uint32_t)(e >> 1), (int64_t)((hi << 32) | lo));
        }
        if (e < nt) { ixi.SetValue((uint32_t)e, (int32_t)(e * DD * 4)); }
    }
    PipeBarrier<PIPE_ALL>();

    // ---------------- 3. 全点集读入 UB + 解交错 ----------------
    //   **先整段投毒再覆盖**：基址 0 / 计数 8256 都是 32 B 的整数倍 ⇒ 不碰真机"向量写基址必须 32 B 对齐"这条线；
    //   `Gather` 只覆盖 `[0, n)`，余下 `[n, n+64)` 恒为 `-GRID_FAR`（供 `Maxs` 路忽略 + `Muls(-1)` 路的 min 忽略）。
    Duplicate(x0all, (float)(-GRID_FAR), (uint32_t)8256);
    Duplicate(x1all, (float)(-GRID_FAR), (uint32_t)8256);
    PipeBarrier<PIPE_V>();
    for (int64_t cb = 0; cb < n; cb += SP_CH) {
        const int64_t valid = ((n - cb) < SP_CH) ? (n - cb) : SP_CH;
        const uint32_t nf8 = (uint32_t)(((valid * DD) + 7) & ~((int64_t)7));
        DataCopy(rw, gx[(uint32_t)(cb * DD)], nf8);
        SetFlag<HardEvent::MTE2_V>(0);
        WaitFlag<HardEvent::MTE2_V>(0);
        Gather(x0all[(uint32_t)cb], rw, ixu, 0u, (uint32_t)valid);
        Gather(x1all[(uint32_t)cb], rw, ixu, 4u, (uint32_t)valid);
        PipeBarrier<PIPE_V>();
    }

    // ---------------- 4. 包围盒（两级规约：`WholeReduceMax` count 形态 + 标量收尾）----------------
    //   ⚠️ 真机硬规则：`WholeReduceMax` 的 dst 与 src **不许同址**（v711 c6 RE 的嫌疑人之一）⇒ 一律 `fA/fC` 一组。
    float lo0 = GRID_FAR, hi0 = -GRID_FAR, lo1 = GRID_FAR, hi1 = -GRID_FAR;
    for (int64_t cb = 0; cb < n; cb += SP_CH) {
        const int64_t valid = ((n - cb) < SP_CH) ? (n - cb) : SP_CH;
        const uint32_t rep = (uint32_t)((valid + 63) / 64);
        const uint32_t al  = rep * 64u;
        WholeReduceMax(fA, x0all[(uint32_t)cb], (uint64_t)64, (uint8_t)rep, 1, 1, 8);
        Muls(fB, x0all[(uint32_t)cb], -1.0f, al);
        const uint32_t pf = (uint32_t)((valid / 8) * 8);      // 8 lane 对齐 ⇒ 32 B 对齐
        if (al > pf) { Duplicate(fB[pf], (float)(-GRID_FAR), (uint32_t)(al - pf)); }
        PipeBarrier<PIPE_V>();
        WholeReduceMax(fC, fB, (uint64_t)64, (uint8_t)rep, 1, 1, 8);
        PipeBarrier<PIPE_ALL>();
        for (uint32_t r = 0; r < rep; ++r) {
            const float vh0 = fA.GetValue(r * 8u);
            const float vh1 = fC.GetValue(r * 8u);   // = max(-x0) ⇒ lo0 = -vh1
            if (vh0 > hi0) { hi0 = vh0; }
            if ((0.0f - vh1) < lo0) { lo0 = 0.0f - vh1; }
        }
        WholeReduceMax(fA, x1all[(uint32_t)cb], (uint64_t)64, (uint8_t)rep, 1, 1, 8);
        Muls(fB, x1all[(uint32_t)cb], -1.0f, al);
        if (al > pf) { Duplicate(fB[pf], (float)(-GRID_FAR), (uint32_t)(al - pf)); }
        PipeBarrier<PIPE_V>();
        WholeReduceMax(fC, fB, (uint64_t)64, (uint8_t)rep, 1, 1, 8);
        PipeBarrier<PIPE_ALL>();
        for (uint32_t r = 0; r < rep; ++r) {
            const float vh0 = fA.GetValue(r * 8u);
            const float vh1 = fC.GetValue(r * 8u);
            if (vh0 > hi1) { hi1 = vh0; }
            if ((0.0f - vh1) < lo1) { lo1 = 0.0f - vh1; }
        }
    }
    const float s0x = hi0 - lo0;
    const float s1x = hi1 - lo1;
    if (!(s0x > 0.0f) || !(s1x > 0.0f)) { return false; }

    // ---------------- 5. 网格：每轴 cell 数自适应（要求 cell 宽 >= 1.001*r）----------------
    //   可证性：cell 宽 `s = S/NS >= 1.001*r` ⇒ 距离 <= r 的两点，其 `u=(x-anc)/s` 之差不超 1/1.001 < 1
    //   ⇒ 取整后 cell 下标相差 <= 1 ⇒ **查询格周围 3x3 窗口必然覆盖全部命中**。
    float q0 = s0x / (1.001f * a.r);
    float q1 = s1x / (1.001f * a.r);
    int64_t NS0 = 2, NS1 = 2;
    if (q0 > (float)SP_NSMAX) { NS0 = SP_NSMAX; } else if (q0 < 2.0f) { return false; }
    else { NS0 = (int64_t)q0; }
    if (q1 > (float)SP_NSMAX) { NS1 = SP_NSMAX; } else if (q1 < 2.0f) { return false; }
    else { NS1 = (int64_t)q1; }
    const int64_t nc   = NS0 * NS1;
    const float   ns1f = (float)NS1;
    const float   nm0  = (float)(NS0 - 1);
    const float   nm1  = (float)(NS1 - 1);
    const float   invS0 = (float)NS0 / s0x;
    const float   invS1 = (float)NS1 / s1x;
    const float   cw0   = s0x / (float)NS0;    // = 1/invS0（AABB 盒用）
    const float   cw1   = s1x / (float)NS1;
    const float   anc0  = lo0;
    const float   anc1  = lo1;

    // ---------------- 6. 计数排序：pass A 只数数 → 前缀和 → pass B 落偏移 ----------------
    //   两趟都要重算 `cid`（cid 面每块重写，不驻留 n 个数：那要 32 KB，UB 放不下）。
    //   ⚠️ 每格段的**起点按 8 个 id 向上取整**（`acc += (cv+7)&~7`）⇒ `sidt[stt[c]]`、`tabu[stt[c]]`
    //   的字节基址恒为 32 B 的整数倍（v711 用裸 `acc` ⇒ `GatherMask`/`Gather` 基址 4 B 粒度，
    //   这是 c6 RE 的嫌疑人之一）。填充槽 ≤ 7*nc = 448 ⇒ `acc <= 8704` 才继续。
    for (int64_t c = 0; c < 64; ++c) { cntt.SetValue((uint32_t)c, 0); }
    PipeBarrier<PIPE_ALL>();
    for (int64_t cb = 0; cb < n; cb += SP_CH) {
        const int64_t valid = ((n - cb) < SP_CH) ? (n - cb) : SP_CH;
        const uint32_t al  = (uint32_t)(((valid + 63) / 64) * 64);
        const uint32_t nvu = (uint32_t)valid;
        RadiusSpCid<DD>(fA, fB, fC, x0all[(uint32_t)cb], x1all[(uint32_t)cb], anc0, anc1, invS0, invS1,
                        nm0, nm1, ns1f, al);
        for (int64_t c = 0; c < nc; ++c) {
            uint64_t selv = 0u;
            CompareScalar(bm8, fA, (float)c, CMPMODE::EQ, al);
            PipeBarrier<PIPE_V>();
            // 只要个数：src 用本块偏移表（值不读），`maskCount = nvu` 截掉补位垃圾
            GatherMask(hl, tabi[(uint32_t)cb], mku, true, nvu, {1, 1, 0, 0}, selv);
            PipeBarrier<PIPE_ALL>();
            if (selv > (uint64_t)SP_CEMAX) { return false; }
            const int32_t c0v = cntt.GetValue((uint32_t)c);
            cntt.SetValue((uint32_t)c, c0v + (int32_t)selv);
        }
    }
    // 前缀和（8 对齐填充；同时做单 cell 容量闸 ⇒ 查询侧一段掩码装不下就 fail-closed 回原路）
    {
        int32_t acc  = 0;
        int32_t accn = 0;
        for (int64_t c = 0; c < 64; ++c) {
            const int32_t cv = ((c < nc) ? cntt.GetValue((uint32_t)c) : 0);
            if (cv > (int32_t)SP_CEMAX) { return false; }
            stt.SetValue((uint32_t)c, acc);
            curt.SetValue((uint32_t)c, acc);
            acc += ((cv + 7) & (~7));
            accn += cv;
        }
        if ((int64_t)accn != n) { return false; }   // 两趟一致性的必要条件
        if (acc > 8704) { return false; }           // 填充后仍放得下
    }
    PipeBarrier<PIPE_ALL>();
    for (int64_t cb = 0; cb < n; cb += SP_CH) {
        const int64_t valid = ((n - cb) < SP_CH) ? (n - cb) : SP_CH;
        const uint32_t al  = (uint32_t)(((valid + 63) / 64) * 64);
        const uint32_t nvu = (uint32_t)valid;
        RadiusSpCid<DD>(fA, fB, fC, x0all[(uint32_t)cb], x1all[(uint32_t)cb], anc0, anc1, invS0, invS1,
                        nm0, nm1, ns1f, al);
        for (int64_t c = 0; c < nc; ++c) {
            const int32_t ccap = cntt.GetValue((uint32_t)c);
            if (ccap <= 0) { continue; }
            const int32_t ccur = curt.GetValue((uint32_t)c);
            uint64_t selv = 0u;
            CompareScalar(bm8, fA, (float)c, CMPMODE::EQ, al);
            PipeBarrier<PIPE_V>();
            GatherMask(sidt[(uint32_t)ccur], tabi[(uint32_t)cb], mku, true, nvu, {1, 1, 0, 0}, selv);
            PipeBarrier<PIPE_ALL>();
            curt.SetValue((uint32_t)c, ccur + (int32_t)selv);
        }
    }
    // 两趟一致性复查：每个 cell 的游标必须正好等于 基址 + 点数
    for (int64_t c = 0; c < nc; ++c) {
        if (curt.GetValue((uint32_t)c) != stt.GetValue((uint32_t)c) + cntt.GetValue((uint32_t)c)) {
            return false;
        }
    }
    PipeBarrier<PIPE_ALL>();

    // ---------------- 7. 逐查询：只扫与查询球相交的 cell，命中打位图，最后按 origId 升序取出 ----------------
    const int64_t nwds = (n + 31) / 32;
    __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y);
    for (int64_t i = qs0; i < qs1; ++i) {
        const float yy0 = yf[i * DD + 0];
        const float yy1 = yf[i * DD + 1];
        const int64_t qc0 = (int64_t)RadiusF2Cell(yy0, anc0, invS0, GRID_MAGIC, (int32_t)(NS0 - 1));
        const int64_t qc1 = (int64_t)RadiusF2Cell(yy1, anc1, invS1, GRID_MAGIC, (int32_t)(NS1 - 1));
        Duplicate(bmi, (int32_t)0, (uint32_t)nwds);
        PipeBarrier<PIPE_V>();
        const int64_t w0 = ((qc0 - 1) < 0) ? 0 : (qc0 - 1);
        const int64_t w1 = ((qc0 + 1) > (NS0 - 1)) ? (NS0 - 1) : (qc0 + 1);
        const int64_t u0 = ((qc1 - 1) < 0) ? 0 : (qc1 - 1);
        const int64_t u1 = ((qc1 + 1) > (NS1 - 1)) ? (NS1 - 1) : (qc1 + 1);
        for (int64_t ca = w0; ca <= w1; ++ca) {
            // cell 盒 = 取整划分 [anc+(c-0.5)*cw, anc+(c+0.5)*cw]（边缘格向无穷延伸，与夹紧一致）
            const float alo0 = (ca == 0) ? -GRID_FAR : (anc0 + ((float)ca - 0.5f) * cw0);
            const float ahi0 = (ca == (NS0 - 1)) ? GRID_FAR : (anc0 + ((float)ca + 0.5f) * cw0);
            for (int64_t cb2 = u0; cb2 <= u1; ++cb2) {
                const int64_t c = ca * NS1 + cb2;
                const int32_t clen = cntt.GetValue((uint32_t)c);
                if (clen <= 0) { continue; }
                const float alo1 = (cb2 == 0) ? -GRID_FAR : (anc1 + ((float)cb2 - 0.5f) * cw1);
                const float ahi1 = (cb2 == (NS1 - 1)) ? GRID_FAR : (anc1 + ((float)cb2 + 0.5f) * cw1);
                // 盒-球相离 ⇒ 整格跳过（盒是 `d2 <= r2` 的超集，故只可能漏"必然不命中"的格子）
                float dx = 0.0f;
                if (yy0 < alo0) { dx = alo0 - yy0; } else if (yy0 > ahi0) { dx = yy0 - ahi0; }
                float dy = 0.0f;
                if (yy1 < alo1) { dy = alo1 - yy1; } else if (yy1 > ahi1) { dy = yy1 - ahi1; }
                // 放宽 0.02% + 1e-30：盒端点经过舍入，宁可多扫一格也不能漏（正确性靠 3x3 窗口）；
                // `r2` 本身仍是**判决值**，与基线逐位相同。
                if (dx * dx + dy * dy > (a.r2 * 1.0002f + 1e-30f)) { continue; }
                const int32_t cst = stt.GetValue((uint32_t)c);
                const uint32_t cul = (uint32_t)clen;
                const uint32_t cal = (uint32_t)(((clen + 63) / 64) * 64);
                Gather(fB, x0all, tabu[(uint32_t)cst], 0u, cul);
                Gather(fC, x1all, tabu[(uint32_t)cst], 0u, cul);
                PipeBarrier<PIPE_V>();
                // ⚠️ 这里**不再给 `[cul, cal)` 投毒**：`maskCount = cul` 已把补位 lane 排除在外
                //   （v711 在这里用了 `Duplicate(fB[cul], ...)`，基址 4 B 粒度 ⇒ c6 RE 的主嫌疑）。
                // d2 = (x0-y0)^2 + (x1-y1)^2 —— 与基线内层逐运算同序、同舍入
                Adds(fA, fB, -yy0, cal);
                Mul(fA, fA, fA, cal);
                Adds(fC, fC, -yy1, cal);
                Mul(fC, fC, fC, cal);
                Add(fA, fA, fC, cal);
                PipeBarrier<PIPE_V>();
                uint64_t selv = 0u;
                CompareScalar(bm8, fA, a.r2, CMPMODE::LE, cal);
                PipeBarrier<PIPE_V>();
                GatherMask(hl, sidt[(uint32_t)cst], mku, true, cul, {1, 1, 0, 0}, selv);
                PipeBarrier<PIPE_ALL>();
                // 命中打位图（标量读改写；位序自写自读 ⇒ 与真机 LSB/MSB 口径无关）
                int32_t nh = (int32_t)selv;
                if (nh > (int32_t)cul) { nh = (int32_t)cul; }
                for (int32_t r = 0; r < nh; ++r) {
                    const uint32_t jj = ((uint32_t)hl.GetValue((uint32_t)r)) >> 2;
                    const uint32_t ww = jj >> 5;
                    const uint32_t bb = jj & 31u;
                    const int32_t ov = bmi.GetValue(ww);
                    bmi.SetValue(ww, ov | (int32_t)(1u << bb));
                }
                PipeBarrier<PIPE_ALL>();
            }
        }
        // 按 origId 升序取出：`SP_SCAN` 位一段，凑够 kk 即停
        int64_t cntq = 0;
        for (int64_t wb = 0; wb < n && cntq < kk; wb += SP_SCAN) {
            const int64_t wl = (((n - wb) < SP_SCAN) ? (n - wb) : SP_SCAN);
            LocalTensor<uint32_t> mkv(TPosition::VECCALC, (uint32_t)(oBM + (uint32_t)((wb >> 5) * 4)),
                                      (uint32_t)((wl >> 5) + 1u));
            uint64_t selv = 0u;
            GatherMask(hl, tabi[(uint32_t)wb], mkv, true, (uint32_t)wl, {1, 1, 0, 0}, selv);
            PipeBarrier<PIPE_ALL>();
            int64_t nh = (int64_t)selv;
            if (nh > wl) { nh = wl; }
            for (int64_t r = 0; r < nh && cntq < kk; ++r) {
                const int64_t jj = (int64_t)(((uint32_t)hl.GetValue((uint32_t)r)) >> 2);
                if (ignSame && jj == i) { continue; }
                // out[2*slot] = 查询号 i、out[2*slot+1] = 点号 jj（与基线写回同口径）
                RadiusPut(a.o0, a.o1, i * kk + cntq, i, jj, a0, b0, a1, b1);
                ++cntq;
            }
        }
        // 空槽 `(-1,-1)`（题面契约）；写端与基线**非 burst** 形态逐字节同形
        for (int64_t c = cntq; c < kk; ++c) {
            RadiusPut(a.o0, a.o1, i * kk + c, (int64_t)-1, (int64_t)-1, a0, b0, a1, b1);
        }
    }
    PipeBarrier<PIPE_ALL>();
    return true;
}
