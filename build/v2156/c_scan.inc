            //   ========================================================================================
            //   [v2156 · 3/3] 2D 网格扫描：3 个 y-row 合成 **一趟**（1 次 CompareScalar + 1 次 GatherMask）
            //   ────────────────────────────────────────────────────────────────────────────────────────
            //   与 v2153 的差别（它的查询内层每查询 3~4 次掩码 + 3~4 次压实 + 3 次 PIPE_ALL）：
            //     · `qix/qiy` 已在本组开头批量算好，这里只读 2 个 int32；
            //     · 3 个 y-row 的 CSR 段先各自 `Gather` 成 **定宽 128 lane 槽**，拼成 512 lane 的连续偏移表
            //       `gstg`（第 4 槽恒毒化）⇒ 之后 `Gather`/`CompareScalar`/`GatherMask` 全部在 512 lane 上做一次，
            //       掩码 = 64 B 正好整 32 B 对齐；
            //     · `s1-s0 == 0` 的空行 `continue`（v2153 也会挡，但这里连带把槽位腾给后面的行）；
            //     · 要扫的窗口外一律毒成 `GRID_FAR`（1e30，平方必溢出 ⇒ 永不命中）：尾段走 64 lane 对齐的
            //       `Duplicate`，头/中缝 <=7 个标量，不再是 v2153 的"逐 lane 标量"；
            //     · `nsel == 0` ⇒ `Duplicate(grow,-1,kpad)` 直接收，不碰桶；
            //     · `nsel <= kk32` ⇒ **跳过 16 桶清零 + 散射 + 块扫描**，寄存器内插入排序后直接落盘；
            //     · 只有 `nsel > kk32` 才走 512 号块分桶，且桶内也换成寄存器排序。
            // ========================================================================================
            PipeBarrier<PIPE_ALL>();
            for (int64_t qq = 0; qq < gn; ++qq) {
                const int64_t  gqi  = qg + qq;
                const uint32_t grof = (uint32_t)(qq * kpad);
                const float    gq0  = yi.GetValue((uint32_t)(qq * DD));
                const float    gq1  = yi.GetValue((uint32_t)(qq * DD + 1));
                const int32_t  qix  = gqix.GetValue((uint32_t)qq);
                const int32_t  qiy  = gqiy.GetValue((uint32_t)qq);
                int64_t r0v[3];
                int64_t r1v[3];
                int32_t nr = 0;
                for (int32_t dy = -1; dy <= 1; ++dy) {
                    const int32_t ry = qiy + dy;
                    if ((ry < 0) || (ry >= gNY)) { continue; }
                    int32_t lx = qix - 1;
                    int32_t rx = qix + 1;
                    if (lx < 0) { lx = 0; }
                    if (rx >= gNX) { rx = gNX - 1; }
                    const int64_t aa = (int64_t)gcnt.GetValue((uint32_t)(ry * gNX + lx));
                    const int64_t bb = (int64_t)gcnt.GetValue((uint32_t)(ry * gNX + rx + 1));
                    if (bb <= aa) { continue; }                       // 空行：本格完全没点，跳过
                    r0v[nr] = aa;
                    r1v[nr] = bb;
                    ++nr;
                }
                bool    ovf   = false;
                int32_t nreal = 0;      // 真命中数
                int32_t ntot  = 0;      // 含 0x7FFFFFFF 填充位的槽数
                int32_t w     = 0;      // 实际写进 grow 的个数
                if (nr > 0) {
                    for (int32_t tp = 0; ; ++tp) {
                        uint32_t pskip[4];
                        uint32_t pcnt[4];
                        int32_t  act = 0;      // 本趟还有几条 y-row 没扫完
                        for (int32_t r = 0; r < 4; ++r) { pskip[r] = 0u; pcnt[r] = 0u; }
                        for (int32_t r = 0; r < nr; ++r) {
                            const int64_t st = r0v[r] + (int64_t)tp * (int64_t)CC;
                            if (st >= r1v[r]) { continue; }
                            ++act;
                            int64_t cn = r1v[r] - st;
                            if (cn > (int64_t)CC) { cn = (int64_t)CC; }
                            const uint32_t base = (uint32_t)st;
                            const uint32_t ba   = base & ~7u;
                            pskip[r] = base - ba;
                            pcnt[r]  = (uint32_t)cn;
                            //   从 `gpid4[ba]` 起取满 128 lane（多取的落在别的格/预置 0 上，稍后一律毒化）
                            Gather(gstg[(uint32_t)(r * SL)], gpidu[ba], 0u, (uint32_t)SL);
                            PipeBarrier<PIPE_V>();
                        }
                        if (act == 0) { break; }   // 3 条 y-row 全部扫完 ⇒ 收工（否则空转会死循环）
                        PipeBarrier<PIPE_ALL>();
                        Gather(gpx, c0, gstgu, 0u, (uint32_t)MW);
                        PipeBarrier<PIPE_V>();
                        Gather(gpy, c1, gstgu, 0u, (uint32_t)MW);
                        PipeBarrier<PIPE_V>();
                        Adds(gd2v, gpx, -gq0, (uint32_t)MW);
                        PipeBarrier<PIPE_V>();
                        Mul(gd2v, gd2v, gd2v, (uint32_t)MW);
                        PipeBarrier<PIPE_V>();
                        Adds(gpy, gpy, -gq1, (uint32_t)MW);
                        PipeBarrier<PIPE_V>();
                        Mul(gpy, gpy, gpy, (uint32_t)MW);
                        PipeBarrier<PIPE_V>();
                        Add(gd2v, gd2v, gpy, (uint32_t)MW);
                        PipeBarrier<PIPE_V>();
                        //   ---- 窗口外毒化（`Duplicate` 的落点/长度都是 8 lane 倍数，头缝 <=7 个标量）----
                        for (int32_t r = 0; r < 4; ++r) {
                            if ((r >= nr) || (pcnt[r] == 0u)) {
                                Duplicate(gd2v[(uint32_t)(r * SL)], GRID_FAR, (uint32_t)SL);
                                PipeBarrier<PIPE_V>();
                            } else {
                                for (uint32_t u = 0u; u < pskip[r]; ++u) {
                                    gd2v.SetValue((uint32_t)(r * SL) + u, GRID_FAR);
                                }
                                const uint32_t af8 = (pskip[r] + pcnt[r] + 7u) & ~7u;
                                if ((uint32_t)SL > af8) {
                                    Duplicate(gd2v[(uint32_t)(r * SL) + af8], GRID_FAR, (uint32_t)SL - af8);
                                    PipeBarrier<PIPE_V>();
                                }
                                for (uint32_t u = pskip[r] + pcnt[r]; u < af8; ++u) {
                                    gd2v.SetValue((uint32_t)(r * SL) + u, GRID_FAR);
                                }
                            }
                        }
                        PipeBarrier<PIPE_ALL>();
                        CompareScalar(gmkr, gd2v, a.r2, CMPMODE::LE, (uint32_t)MW);
                        PipeBarrier<PIPE_V>();
                        const uint32_t o8 = ((uint32_t)nreal + 7u) & ~7u;
                        if ((o8 + (uint32_t)MW) > 1024u) { ovf = true; break; }
                        //   压实落点必须 8 lane 对齐：先把 [nreal, o8) 的缝填成"排序永远排最后"的 0x7FFFFFFF
                        for (uint32_t u = (uint32_t)nreal; u < o8; ++u) { ghb.SetValue(u, 0x7FFFFFFF); }
                        PipeBarrier<PIPE_ALL>();
                        uint64_t sv = 0;
                        GatherMask(ghb[o8], gstgu, gmku, true, (uint32_t)MW, {1, 1, 0, 0}, sv);
                        PipeBarrier<PIPE_ALL>();
                        nreal += (int32_t)sv;
                        ntot   = (int32_t)o8 + (int32_t)sv;
                        if (nreal > 575) { ovf = true; break; }
                    }
                }
                if (ovf) {
                    //   容量/桶溢出 ⇒ 不置 fastMask，交回下面的主循环从零重算（逐位与基线一致）
                    PipeBarrier<PIPE_ALL>();
                } else if (nreal <= 0) {
                    //   ---- [3/3-c] 本查询**一个命中都没有**：直接 `(-1,-1)`，不碰任何分桶 ----
                    Duplicate(grow, (int32_t)-1, (uint32_t)kpad);
                    PipeBarrier<PIPE_ALL>();
                    fastMask |= (1u << (uint32_t)qq);
                } else if ((nreal <= kk32) && (ntot <= 48)) {
                    //   ---- [3/3-d] 稀疏常见档：命中数 <= kk32 ⇒ 跳过分桶，寄存器内插入排序 ----
                    //   `ntot <= kk32 + 7`（缝最多 7 个），远小于 48；`0x7FFFFFFF` 自然沉底。
                    int32_t tv[48];
                    for (int32_t u = 0; u < ntot; ++u) { tv[u] = ghb.GetValue((uint32_t)u); }
                    for (int32_t u = 1; u < ntot; ++u) {
                        const int32_t vv = tv[u];
                        int32_t p = u - 1;
                        while ((p >= 0) && (tv[p] > vv)) { tv[p + 1] = tv[p]; --p; }
                        tv[p + 1] = vv;
                    }
                    Duplicate(grow, (int32_t)-1, (uint32_t)kpad);
                    PipeBarrier<PIPE_ALL>();
                    for (int32_t u = 0; u < nreal; ++u) { grow.SetValue((uint32_t)u, (tv[u] >> 2)); }
                    PipeBarrier<PIPE_ALL>();
                    w = nreal;
                } else {
                    //   ---- 命中数 > kk32：按 512 号块分桶（块升序 × 块内升序 = 全局升序），桶内也用寄存器排序 ----
                    for (int32_t b = 0; b <= nu; ++b) { gbc.SetValue((uint32_t)b, 0); }
                    PipeBarrier<PIPE_ALL>();
                    int32_t bad = 0;
                    for (int32_t u = 0; u < ntot; ++u) {
                        const int32_t idv = ghb.GetValue((uint32_t)u);
                        if (idv == 0x7FFFFFFF) { continue; }
                        const int32_t bk = (idv >> 11);          // j = idv>>2 ⇒ 512 号块 = j>>9 = idv>>11
                        if ((bk < 0) || (bk >= nu)) { bad = 1; break; }
                        const int32_t bcc = gbc.GetValue((uint32_t)bk);
                        if (bcc >= 48) { bad = 1; break; }
                        gbin.SetValue((uint32_t)(bk * 48 + bcc), idv);
                        gbc.SetValue((uint32_t)bk, bcc + 1);
                    }
                    if (bad != 0) {
                        ovf = true;
                        PipeBarrier<PIPE_ALL>();
                    } else {
                        Duplicate(grow, (int32_t)-1, (uint32_t)kpad);
                        PipeBarrier<PIPE_ALL>();
                        for (int32_t b = 0; (b < nu) && (w < kk32); ++b) {
                            const int32_t bn2 = gbc.GetValue((uint32_t)b);
                            if (bn2 <= 0) { continue; }
                            int32_t tv[48];
                            for (int32_t u = 0; u < bn2; ++u) { tv[u] = gbin.GetValue((uint32_t)(b * 48 + u)); }
                            for (int32_t u = 1; u < bn2; ++u) {
                                const int32_t vv = tv[u];
                                int32_t p = u - 1;
                                while ((p >= 0) && (tv[p] > vv)) { tv[p + 1] = tv[p]; --p; }
                                tv[p + 1] = vv;
                            }
                            for (int32_t u = 0; (u < bn2) && (w < kk32); ++u) {
                                grow.SetValue((uint32_t)w, (tv[u] >> 2));   // gpid4 里存的是 j*4
                                ++w;
                            }
                        }
                        PipeBarrier<PIPE_ALL>();
                    }
                }
                if (!ovf) {
                    //   `grow` 已由 `Duplicate` 铺满 -1，[0,w) 是 j 升序的前 w 个 ⇒ 与基线的
                    //   "扫描序 first-K" 完全等价（题目按扫描序截断，不按距离）。
                    Adds(rowJ[grof], grow, (int32_t)0, (uint32_t)kpad);
                    if (w == kk32) {
                        Duplicate(rowI[grof], (int32_t)gqi, (uint32_t)kpad);
                        PipeBarrier<PIPE_V>();
                    } else {
                        //   空槽必须 (-1,-1)：v2153 的 bug#1 就是这里漏了，写成 qix
                        Duplicate(rowI[grof], (int32_t)-1, (uint32_t)kpad);
                        PipeBarrier<PIPE_ALL>();
                        for (int32_t u = 0; u < w; ++u) { rowI.SetValue(grof + (uint32_t)u, (int32_t)gqi); }
                        PipeBarrier<PIPE_ALL>();
                    }
                    fastMask |= (1u << (uint32_t)qq);
                }
            }
            PipeBarrier<PIPE_ALL>();
