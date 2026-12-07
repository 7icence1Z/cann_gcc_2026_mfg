    // ================================================================================================
    //   [v2156 · 唯一变量] c6 的 2D 网格臂：向量化建表 + 放宽摊销门 + 查询期内层去标量
    //   ────────────────────────────────────────────────────────────────────────────────────────────
    //   参考 `ops/radius/v2153-c6-true2d`（6/6 精确但对 910B3 **零增益**）后定位到它没兑现的两条根因：
    //     (A) 建表是**纯标量 O(n)**（每点 2 次 `GetValue` + 1 次 `SetValue` ≈ 82 cycle/点）⇒ n=2048 就要
    //         106 K cycle，比它省下来的 18.7 K cycle 贵 5.7 倍，摊销门 `nq*sv*480 >= n*164` 于是永假；
    //     (B) 查询内层**每条查询**各自跑 3~4 次 `CompareScalar` + `GatherMask` + 一次 V→S，还叠 3 次
    //         `PIPE_ALL`，2D 臂的每查询价根本没比基线（1244 cycle）低。
    //   本包逐条对症，改动**全部落在 `RadiusUbDirect` 内部**，三条加速：
    //     ① 向量化 2D 网格建表 —— `c0/c1` 按 384 点分块，用 `Adds/Muls/Maxs/Mins/Cast<CAST_TRUNC>` 直接
    //        把 `cid = iy*gx + ix` 算成 int32（**严禁 `Muls<int32_t>`**：`gx<=16` 走 f32 乘法再截断），
    //        标量只剩 `gcnt[cid]++` 与散射 `gpid4`，建表价从 ~82 降到 ~50 cycle/点；
    //     ② 放宽摊销门 —— `nq*sv*480 >= n*50`（原 `n*164`），并把 `blkBase` 的口径换成"3×3 邻域要扫几个
    //        512 块"而不是整核块数，使 n=2048/nq>=72 与真 c6（n<8192、nq≈300）必定进 2D 臂；
    //     ③ 查询内层去标量 —— `qix/qiy` 按 `gn<=16` 一批向量算完；3 个 y-row 合并成**一趟**向量扫描
    //        （1 次 `CompareScalar` + 1 次 `GatherMask`）；`s1-s0==0` 的空行直接 `continue`；
    //        `nsel==0` 走 `Duplicate(-1)`；`nsel<=kk32` 跳过分桶，寄存器内插入排序。
    //   ────────────────────────────────────────────────────────────────────────────────────────────
    //   UB 布局：不新增 tensor 语义，只吃两块**载入期已死**的静态空闲区（原 v2153 的 uG2D 同址）
    //     区域 A = `uRAW + (alN+512)*4` 起（紧贴 `gpid4` 之后； = 原 uIXC 尾段 + 原 uG2D 区）
    //              alN=8192 时可用 = uT0(148608) - uGA(134272) = 14336 B，本包用 11552 B
    //     区域 B = `uEndT` 起（`tmpl` 之后的静态空闲区 [185856, 188*1024) = 6656 B），本包用 4736 B
    //   禁止清单自检：无 `And<uint8_t>/And<int32_t>`、无"无符号量直接转 float"、无 `Muls<int32_t>`、
    //     无 `Duplicate<int64_t>`、无 `Select(`、无 `CAST_FLOOR`；`Gather/GatherMask/Duplicate/
    //     CompareScalar` 的落点与长度全部 32 B(8 lane) / 64 lane 对齐。
    // ================================================================================================
    const int32_t uGPID = uRAW;                                   // gpid4 = (alN+512) 个 int32
    const int32_t uGA   = uRAW + ((int32_t)alN + 512) * 4;        // 区域 A 起点（alN=8192 ⇒ 134272）
    const int32_t uGB   = uEndT;                                  // 区域 B 起点（185856）
    static_assert(uEndT + 4736 <= 188 * 1024, "v2156 region B UB budget violated");

    LocalTensor<int32_t>  gpid4 (TPosition::VECCALC, uGPID, (uint32_t)(alN + 512));
    LocalTensor<uint32_t> gpidu = gpid4.template ReinterpretCast<uint32_t>();
    LocalTensor<int32_t>  gcur  (TPosition::VECCALC, uGA +     0, 260u);    // 散射游标（nc+1）
    LocalTensor<int32_t>  gcnt  (TPosition::VECCALC, uGA +  1024, 260u);    // CSR 行指针（nc+2）
    LocalTensor<float>    gpx   (TPosition::VECCALC, uGA +  2048, 512u);    // 坐标 x 暂存（建表期 = f32 临时 a）
    LocalTensor<float>    gpy   (TPosition::VECCALC, uGA +  4096, 512u);    // 坐标 y 暂存（建表期 = f32 临时 b）
    LocalTensor<float>    gd2v  (TPosition::VECCALC, uGA +  6144, 512u);    // d2 平面（建表期 = cid 的 int32 视图）
    LocalTensor<uint8_t>  gmkr  (TPosition::VECCALC, uGA +  8192,  64u);    // 512 bit 掩码 = 64 B
    LocalTensor<int32_t>  gbin  (TPosition::VECCALC, uGA +  8256, 768u);    // 16 个 512 号块 x 48 槽
    LocalTensor<int32_t>  gbc   (TPosition::VECCALC, uGA + 11328,  24u);    // 块内计数
    LocalTensor<int32_t>  grow  (TPosition::VECCALC, uGA + 11424,  32u);    // 本查询的前 K 个 j（-1 收边）
    LocalTensor<int32_t>  gstg  (TPosition::VECCALC, uGA + 11552, 512u);    // 3 段偏移表拼接（GatherMask 的源）
    LocalTensor<int32_t>  ghb   (TPosition::VECCALC, uGB +     0, 1024u);   // 命中 id（0x7FFFFFFF 填空隙）
    LocalTensor<int32_t>  gqof  (TPosition::VECCALC, uGB +  4096,  32u);    // stride-2 偏移表（0,8,16,...）
    LocalTensor<float>    gqfx  (TPosition::VECCALC, uGB +  4224,  32u);
    LocalTensor<float>    gqfy  (TPosition::VECCALC, uGB +  4352,  32u);
    LocalTensor<int32_t>  gqix  (TPosition::VECCALC, uGB +  4480,  32u);    // 本组查询的格号 ix
    LocalTensor<int32_t>  gqiy  (TPosition::VECCALC, uGB +  4608,  32u);    // 本组查询的格号 iy
    LocalTensor<int32_t>  gcid  = gd2v.template ReinterpretCast<int32_t>();
    LocalTensor<uint32_t> gstgu = gstg.template ReinterpretCast<uint32_t>();
    LocalTensor<uint32_t> gmku  = gmkr.template ReinterpretCast<uint32_t>();
    LocalTensor<uint32_t> gqou  = gqof.template ReinterpretCast<uint32_t>();

    constexpr int32_t BCH = 384;   // 建表分块点数（64 的倍数：`Cast` 的 calCount 与 `gqof` 落点都要 8 lane 对齐）
    constexpr int32_t SL  = 128;   // 每个 y-row 每趟的固定槽宽（lane）
    constexpr int32_t CC  = 120;   // 每个 y-row 每趟最多取 120 点（skip<=7 ⇒ skip+cnt<=127<SL）
    constexpr int32_t MW  = 512;   // SL * 4：3 个 y-row 槽 + 1 个恒毒化槽（凑 64 lane 对齐 ⇒ 掩码 64 B 整 32 B）

    bool    g2d  = false;
    int32_t gNX  = 0;
    int32_t gNY  = 0;
    float   gBnX = 0.0f;
    float   gBnY = 0.0f;
    float   gIvX = 1.0f;
    float   gIvY = 1.0f;

    //   `qix/qiy` 批量化的 stride-2 偏移表：0,8,16,...（DD=2 的 float 字节步长 = 8）
    for (int32_t u = 0; u < 8; ++u) { gqof.SetValue((uint32_t)u, u * 8); }
    PipeBarrier<PIPE_ALL>();
    for (uint32_t sp = 8u; sp < 32u; sp <<= 1) {
        const uint32_t r8 = ((32u - sp) < sp) ? (32u - sp) : sp;
        const int32_t  c8 = (int32_t)((r8 + 7u) & ~7u);
        Adds(gqof[sp], gqof, (int32_t)(sp * 8u), c8);
        PipeBarrier<PIPE_V>();
    }

    {
        //   ---- T1 精确 bbox（标量一遍 O(n)；偏小会漏配对，不能采样）----
        float mnx = c0.GetValue(0u);
        float mxx = mnx;
        float mny = c1.GetValue(0u);
        float mxy = mny;
        for (int64_t j = 1; j < n; ++j) {
            const float xv = c0.GetValue((uint32_t)j);
            const float yv = c1.GetValue((uint32_t)j);
            if (xv < mnx) { mnx = xv; }
            if (xv > mxx) { mxx = xv; }
            if (yv < mny) { mny = yv; }
            if (yv > mxy) { mxy = yv; }
        }
        const float spx = mxx - mnx;
        const float spy = mxy - mny;
        //   ---- T2 网格：格宽 = span/gx >= r ⇒ 3x3 邻域对半径 r 是完备的；上限 16x16 ----
        if ((spx > 3.0f * a.r) && (spy > 3.0f * a.r)) {
            int32_t gx = (int32_t)(spx / a.r);
            int32_t gy = (int32_t)(spy / a.r);
            if (gx > 16) { gx = 16; }
            if (gy > 16) { gy = 16; }
            if (gx < 1) { gx = 1; }
            if (gy < 1) { gy = 1; }
            const int32_t nc = gx * gy;
            if (nc >= 16) {
                //   1.0001 的余量保证真点的 (x-bx0)*ivx < gx（量化后落在 [0,gx-1]），
                //   于是"x 夹到 gx"只可能命中 c0 尾部 GRID_FAR 的 garbage lane ⇒ 它们全被赶到哨兵桶 nc。
                const float ivx  = (float)gx / (spx * 1.0001f + 1.0e-6f);
                const float ivy  = (float)gy / (spy * 1.0001f + 1.0e-6f);
                const float fn   = (float)n;
                const float av9  = 9.0f * fn / (float)nc;                                 // 每查询 3x3 候选点数
                const float hEst = 3.14159265f * a.r2 * fn / (spx * spy + 1.0e-30f);      // 期望命中数
                float hPess = hEst + hEst;                                                // 命中密度按 2x 悲观
                if (hPess < 0.5f) { hPess = 0.5f; }
                float scanPts = (float)kk32 * fn / hPess;
                int32_t blkBase = (int32_t)(scanPts / 512.0f) + 1;
                if (blkBase > nu) { blkBase = nu; }
                if (blkBase < 1) { blkBase = 1; }
                int32_t bc = (int32_t)((av9 + 511.0f) / 512.0f);
                if (bc < 1) { bc = 1; }
                const int32_t sv = blkBase - bc;                                          // 每查询省下的 512 块数
                const bool capOK = (av9 <= 576.0f) && (hEst <= 400.0f);
                //   ---- 摊销门：建表 n*50 cycle 是**每核**固定价，省下的是 nq*sv*480 ----
                const bool worth = capOK && (sv >= 2) &&
                                   ((int64_t)nq * (int64_t)sv * 480 >= (int64_t)n * 50);
                if (worth) {
                    //   ---- T3 向量化 UB CSR：向量算 cid，标量只做 gcnt++ / 散射 ----
                    const float fgx = (float)gx;
                    const float fgy = (float)(gy - 1);
                    for (int32_t c = 0; c <= nc; ++c) { gcnt.SetValue((uint32_t)c, 0); }
                    for (uint32_t u = 0u; u < (uint32_t)(alN + 512); ++u) { gpid4.SetValue(u, 0); }
                    PipeBarrier<PIPE_ALL>();
                    //   第 1 遍：只数数
                    for (uint32_t base = 0u; base < alN; base += (uint32_t)BCH) {
                        uint32_t cnt = alN - base;
                        if (cnt > (uint32_t)BCH) { cnt = (uint32_t)BCH; }
                        Adds(gpx, c0[base], -mnx, cnt);
                        PipeBarrier<PIPE_V>();
                        Muls(gpx, gpx, ivx, cnt);
                        PipeBarrier<PIPE_V>();
                        Maxs(gpx, gpx, 0.0f, cnt);
                        PipeBarrier<PIPE_V>();
                        Mins(gpx, gpx, fgx, cnt);
                        PipeBarrier<PIPE_V>();
                        Adds(gpy, c1[base], -mny, cnt);
                        PipeBarrier<PIPE_V>();
                        Muls(gpy, gpy, ivy, cnt);
                        PipeBarrier<PIPE_V>();
                        Maxs(gpy, gpy, 0.0f, cnt);
                        PipeBarrier<PIPE_V>();
                        Mins(gpy, gpy, fgy, cnt);
                        PipeBarrier<PIPE_V>();
                        Cast(gcid, gpy, RoundMode::CAST_TRUNC, (int32_t)cnt);
                        PipeBarrier<PIPE_V>();
                        Cast(gpy, gcid, RoundMode::CAST_NONE, (int32_t)cnt);
                        PipeBarrier<PIPE_V>();
                        Muls(gpy, gpy, fgx, cnt);
                        PipeBarrier<PIPE_V>();
                        Cast(gcid, gpx, RoundMode::CAST_TRUNC, (int32_t)cnt);
                        PipeBarrier<PIPE_V>();
                        Cast(gpx, gcid, RoundMode::CAST_NONE, (int32_t)cnt);
                        PipeBarrier<PIPE_V>();
                        Add(gpy, gpy, gpx, cnt);
                        PipeBarrier<PIPE_V>();
                        Cast(gcid, gpy, RoundMode::CAST_TRUNC, (int32_t)cnt);
                        PipeBarrier<PIPE_V>();
                        SetFlag<HardEvent::V_S>(0);
                        WaitFlag<HardEvent::V_S>(0);
                        for (uint32_t u = 0u; u < cnt; ++u) {
                            const int32_t c = gcid.GetValue(u);
                            gcnt.SetValue((uint32_t)c, gcnt.GetValue((uint32_t)c) + 1);
                        }
                        PipeBarrier<PIPE_ALL>();
                    }
                    //   前缀和（含哨兵桶 nc：真点总数 = n，garbage lane 从 n 往后排）
                    int32_t accs = 0;
                    for (int32_t c = 0; c < nc; ++c) {
                        const int32_t vv = gcnt.GetValue((uint32_t)c);
                        gcnt.SetValue((uint32_t)c, accs);
                        accs += vv;
                    }
                    gcnt.SetValue((uint32_t)nc, accs);
                    for (int32_t c = 0; c <= nc; ++c) { gcur.SetValue((uint32_t)c, gcnt.GetValue((uint32_t)c)); }
                    PipeBarrier<PIPE_ALL>();
                    //   第 2 遍：重算 cid 后散射（真点必然落在 [0,n)，garbage lane 被哨兵桶收进 [n, alN+512)）
                    for (uint32_t base = 0u; base < alN; base += (uint32_t)BCH) {
                        uint32_t cnt = alN - base;
                        if (cnt > (uint32_t)BCH) { cnt = (uint32_t)BCH; }
                        Adds(gpx, c0[base], -mnx, cnt);
                        PipeBarrier<PIPE_V>();
                        Muls(gpx, gpx, ivx, cnt);
                        PipeBarrier<PIPE_V>();
                        Maxs(gpx, gpx, 0.0f, cnt);
                        PipeBarrier<PIPE_V>();
                        Mins(gpx, gpx, fgx, cnt);
                        PipeBarrier<PIPE_V>();
                        Adds(gpy, c1[base], -mny, cnt);
                        PipeBarrier<PIPE_V>();
                        Muls(gpy, gpy, ivy, cnt);
                        PipeBarrier<PIPE_V>();
                        Maxs(gpy, gpy, 0.0f, cnt);
                        PipeBarrier<PIPE_V>();
                        Mins(gpy, gpy, fgy, cnt);
                        PipeBarrier<PIPE_V>();
                        Cast(gcid, gpy, RoundMode::CAST_TRUNC, (int32_t)cnt);
                        PipeBarrier<PIPE_V>();
                        Cast(gpy, gcid, RoundMode::CAST_NONE, (int32_t)cnt);
                        PipeBarrier<PIPE_V>();
                        Muls(gpy, gpy, fgx, cnt);
                        PipeBarrier<PIPE_V>();
                        Cast(gcid, gpx, RoundMode::CAST_TRUNC, (int32_t)cnt);
                        PipeBarrier<PIPE_V>();
                        Cast(gpx, gcid, RoundMode::CAST_NONE, (int32_t)cnt);
                        PipeBarrier<PIPE_V>();
                        Add(gpy, gpy, gpx, cnt);
                        PipeBarrier<PIPE_V>();
                        Cast(gcid, gpy, RoundMode::CAST_TRUNC, (int32_t)cnt);
                        PipeBarrier<PIPE_V>();
                        SetFlag<HardEvent::V_S>(0);
                        WaitFlag<HardEvent::V_S>(0);
                        for (uint32_t u = 0u; u < cnt; ++u) {
                            const int32_t c  = gcid.GetValue(u);
                            const int32_t pp = gcur.GetValue((uint32_t)c);
                            gcur.SetValue((uint32_t)c, pp + 1);
                            gpid4.SetValue((uint32_t)pp, (int32_t)((int64_t)(base + u) * 4));
                        }
                        PipeBarrier<PIPE_ALL>();
                    }
                    //   `gstg` 里"本趟用不到的槽"会被 `Gather` 当偏移表读 ⇒ 必须先全清零，
                    //   否则未初始化 UB 的任意位型会被当成字节偏移去索引 c0/c1（真机必炸）。
                    Duplicate(gstg, (int32_t)0, (uint32_t)MW);
                    PipeBarrier<PIPE_V>();
                    g2d  = true;
                    gNX  = gx;
                    gNY  = gy;
                    gBnX = mnx;
                    gBnY = mny;
                    gIvX = ivx;
                    gIvY = ivy;
                }
            }
        }
    }
