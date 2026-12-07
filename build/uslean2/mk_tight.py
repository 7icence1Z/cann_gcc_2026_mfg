import io, hashlib, sys
P = r'ops\radius\v2479-c5v8\op_kernel\radius.cpp'
t = io.open(P, encoding='utf-8', newline='').read()
h0 = hashlib.md5(t.encode('utf-8')).hexdigest()

def rep(old, new, cnt=1):
    global t
    n = t.count(old)
    assert n == cnt, 'anchor count %d != %d for %r' % (n, cnt, old[:60])
    t = t.replace(old, new, cnt)

# ---- E1: hoist UB struct + base ptrs + gBB + padF, right after nqA ----
A1 = '    const int32_t nqA = (DD == 2) ? 4 : 5;\n'
rep(A1, A1 + '''    // ===== [v2479-c5v8 · 兜底] 变量提前到「选格数」之前：下面要先用 bbox 量 span 再定 G =====
    //   只是把父包在同一函数里的这些声明**上移**（`RadiusCsrUB` 全函数只能有一个实例，重复声明 = 栈翻倍），
    //   不改任何一行语义；`bH` 不用（fp16 档 H 组恒落 o1，见阶梯里 `hN = f16s ? 1 : 2`）。
    RadiusCsrUB<DD> u;
    const float INF = 3.402823466e38f;
    const float POISON = 1.0e30f;
    __gm__ uint8_t *b0 = reinterpret_cast<__gm__ uint8_t *>(a.o0);
    __gm__ uint8_t *b1 = reinterpret_cast<__gm__ uint8_t *>(a.o1);
    GlobalTensor<float> gBB;
    DataCopyPadExtParams<float> padF = {false, 0, 0, 0.0f};
''')

# ---- E2: drop the later duplicate decls ----
rep('''    RadiusCsrUB<DD> u;
    const float INF = 3.402823466e38f;
    const float POISON = 1.0e30f;
    __gm__ uint8_t *b0 = reinterpret_cast<__gm__ uint8_t *>(a.o0);
    __gm__ uint8_t *b1 = reinterpret_cast<__gm__ uint8_t *>(a.o1);
    // [v2102] H 组''', '''    //   （`u` / `INF` / `POISON` / `b0` / `b1` / `padF` 已在选格数之前声明，见上）
    // [v2102] H 组''')

# ---- E3: gBB out of the multi-decl ----
rep('    GlobalTensor<float> gBB, gPH, gQH, gSX', '    GlobalTensor<float> gPH, gQH, gSX')

# ---- E4: drop later padF decl ----
rep('    DataCopyPadExtParams<float> padF = {false, 0, 0, 0.0f};\n    DataCopyPadExtParams<int32_t> padI', '    DataCopyPadExtParams<int32_t> padI')

# ---- E5: pre-scan + tight gate on the 729 rung ----
OLD5 = '''            bool picked = false;
            // [v2479-c5v8] 阶梯最前面加一档 `C = 729 / G = 9`，只给 `DD == 3 ∧ FP16`（= c5）。
            //   容量式与父包同一条：`hB + nqA*qStep + npA*pSE + stB + 32 <= gO`，`hB = 1280 + 320*C`。
            //   `C` 从 1728 降到 729 ⇒ `hB` 少 2*40*(1728-729)*4 B ⇒ 只要 1728 装得下，729 必装得下；
            //   万一 729 装不下，照父包阶梯退 1728 —— 那时 `v` 由 `2r/c > 1` 自动回到 27，与父包逐位等价。
            if ((DD == 3) && FP16) {
                const int32_t cp0 = 729;
                const uint64_t hB0 = 40ull * 8ull * 4ull + 2ull * 40ull * (uint64_t)cp0 * 4ull;
                const uint64_t a00 = hB0 + (uint64_t)nqA * qStep + (uint64_t)npA * pSE + stB;
                if (a00 + 32ull <= gO) { C = cp0; G = 9; picked = true; }
            }
'''
NEW5 = '''            bool picked = false;
            // ===== [v2479-c5v8 · 兜底] `tight` = 「`2r ≤ span/G`（G = 9）三轴同时成立」=====
            //   **为什么必须在选 C 之前算它**：`v = (⌈2r/c⌉+1)³` 只在 `tight` 时才是 8；若 `tight` 不成立
            //   而 C 已经降到 729，则 `v = 27`、池长 `al ≈ 27n/729 = n/27`（c5 的 n 下 ≈ 2187 > pcap=2048）
            //   ⇒ L5042 的 `al64 <= pcap` 整块跳过 ⇒ **不只是池没了，`qsArm`（96-lane 臂，c5 现在 1576/1669
            //   的查询靠它）也一起没了** ⇒ 落到纯标量链，约 −35%。所以 `tight` 为假时**根本不试 729**，
            //   C 照父包取 1728 ⇒ 后面 `c5v8 = … && (C == 729)` 恒假 ⇒ 逐字面量退回父包（收益区间 [0, +1.85]）。
            //   `tight` 逐核算一次即可：`r` 与 `span` 都是核级常量（`span` 是全 40 核 bbox 归约后的结果）。
            bool tight = false;
            if ((DD == 3) && FP16) {
                //   本核 8 段 × 16 点抽样 bbox ⇒ gBB[bid*8]，sync#0，再读回 40 行求全局 bbox。
                //   （与下面阶段 1 **同一段逻辑、同一份 GM 缓冲**；阶段 1 稍后会用同样的值覆写一遍，幂等。）
                float bmnx = INF, bmny = INF, bmnz = INF, bmxx = -INF, bmxy = -INF, bmxz = -INF;
                for (int32_t b8 = 0; b8 < 8; ++b8) {
                    int64_t st = p0 + ((((int64_t)npt * (int64_t)b8) / 8LL) & ~(int64_t)15);
                    if (p1 - st < 16) { st = (n >= (int64_t)16) ? (n - (int64_t)16) : (int64_t)0; }
                    if (st + 16 > n || st < 0) { continue; }
                    RadiusCsrLoadPts<DD, FP16>(u.raw, u.halves, a.x, st, 16);
                    for (int32_t tt = 0; tt < 16; ++tt) {
                        const float vx = u.raw.GetValue((uint32_t)(tt * DD + 0));
                        const float vy = u.raw.GetValue((uint32_t)(tt * DD + 1));
                        if (vx < bmnx) { bmnx = vx; } if (vx > bmxx) { bmxx = vx; }
                        if (vy < bmny) { bmny = vy; } if (vy > bmxy) { bmxy = vy; }
                        if (DD == 3) {
                            const float vz = u.raw.GetValue((uint32_t)(tt * DD + 2));
                            if (vz < bmnz) { bmnz = vz; } if (vz > bmxz) { bmxz = vz; }
                        }
                    }
                }
                u.raw.SetValue(0u, bmnx); u.raw.SetValue(1u, bmxx);
                u.raw.SetValue(2u, bmny); u.raw.SetValue(3u, bmxy);
                u.raw.SetValue(4u, bmnz); u.raw.SetValue(5u, bmxz);
                u.raw.SetValue(6u, 0.0f); u.raw.SetValue(7u, 0.0f);
                PipeBarrier<PIPE_ALL>();
                gBB.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(b1));   // fp16 ⇒ H 组落 o1
                DataCopyPad(gBB[(uint32_t)(a.bid * 8)], u.raw, {1u, 32u, 0u, 0u, 0u});
                PipeBarrier<PIPE_ALL>();
                syncAll();
                DataCopyPad(u.hrow, gBB, {1u, (uint32_t)(40u * 32u), 0u, 0u, 0u}, padF);
                PipeBarrier<PIPE_ALL>();
                float bmn[3]; float bmx[3];
                bmn[0] = INF; bmn[1] = INF; bmn[2] = INF;
                bmx[0] = -INF; bmx[1] = -INF; bmx[2] = -INF;
                for (int32_t rr = 0; rr < 40; ++rr) {
                    for (int32_t d = 0; d < DD; ++d) {
                        const float lo = u.hrow.GetValue((uint32_t)(rr * 8 + 2 * d));
                        const float hi = u.hrow.GetValue((uint32_t)(rr * 8 + 2 * d + 1));
                        if (lo > hi) { continue; }
                        if (lo < bmn[d]) { bmn[d] = lo; }
                        if (hi > bmx[d]) { bmx[d] = hi; }
                    }
                }
                tight = true;
                for (int32_t d = 0; d < DD; ++d) {
                    const float sp = bmx[d] - bmn[d];
                    const float c9 = sp / 9.0f;                  // G = 9 的格边长
                    if (!(2.0f * a.r <= c9)) { tight = false; }  // 与阶段 1 的 `cs[d] = span/G` 同一比式
                }
            }
            // [v2479-c5v8] 台阶最前面加一档 `C = 729 / G = 9`，**仅在 tight 时**。
            //   容量式与父包同一条：`hB + nqA*qStep + npA*pSE + stB + 32 <= gO`，`hB = 1280 + 320*C`。
            //   `C` 从 1728 降到 729 ⇒ `hB` 少 2*40*(1728-729)*4 B ⇒ 只要 1728 装得下，729 必装得下。
            //   `!tight` ⇒ 这一档不参与 ⇒ 落到父包 1728 档 ⇒ 与父包逐字面量等价（见 E6 的 `C == 729` 合取）。
            if ((DD == 3) && FP16 && tight) {
                const int32_t cp0 = 729;
                const uint64_t hB0 = 40ull * 8ull * 4ull + 2ull * 40ull * (uint64_t)cp0 * 4ull;
                const uint64_t a00 = hB0 + (uint64_t)nqA * qStep + (uint64_t)npA * pSE + stB;
                if (a00 + 32ull <= gO) { C = cp0; G = 9; picked = true; }
            }
'''
rep(OLD5, NEW5)

# ---- E6: c5v8 requires C == 729 ----
rep('    const bool c5v8 = (DD == 3) && FP16;\n',
    '''    //   [v2479-c5v8 · 兜底] 第三个合取项 `C == 729`：格数一旦退回父包的 1728（`!tight`），
    //   整个 c5v8 分支（锚格 `gmn+r` / 每轴 2 格 / 下界 0）**全部关掉** ⇒ 余下每一条都是父包字面量。
    const bool c5v8 = (DD == 3) && FP16 && (C == 729);
''')

open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('md5', h0, '->', hashlib.md5(t.encode('utf-8')).hexdigest())
print('bytes', len(t.encode('utf-8')), 'lines', t.count('\n'))
