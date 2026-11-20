// ============ [v331] 二维分块向量门控扫描（fp32 · !seg · 全长升序） ============
// 与 v327（第 139 炮，8/8 Pass）**只差分块几何**，语义与门控对冲一条不删：
//   v327 = 外层「查询批 VEC_QB=16」→ 内层「x 块 VEC_CH」⇒ 每块 x 每 16 条查询搬一次；
//   v331 = 外层「查询瓦片 VEC_QT」→ 内层「x 块 VEC_CH」，瓦片内再按 VEC_QB 条一批把
//          向量臂/标量臂分离（gate 槽只按 QB 开，UB 不涨）。
//   ⇒ x 的 GM 流量 = ceil(mq / VEC_QT) × n × DD×4，**除以 VEC_QT**（v327 是除以 16）。
// 语义为什么逐字节相同（不是"应该"相同，五条前提都可证）：
//   ① !seg ⇒ bx<=1 && by<=1 ⇒ gate322 = (bx>1||by>1) && … = false ⇒ a.bhead 恒 false
//      ⇒ RadiusScanQuery 的 p0end = xe = n、p1end = xb = 0 ⇒ pass 0 = [0,n)、pass 1 = [0,0) 空
//      ⇒ 就是一条 j 升序的全长扫描。本函数的遍历序 = 瓦片升序 → x 块升序 → 块内 j 升序；
//      瓦片之间查询互不重叠（各写各的槽）⇒ **每条查询自己的 j 序仍是 [0,n) 一次升序**；
//   ② xbe = 0、xb = 0 ⇒ v313 = probe && (xbe>xb) && n>0 = false ⇒ probe 对 !seg 是死开关；
//   ③ 门是**超集**：r2s = r2*1.01 + 1e-30 >= r2 ⇒ 指示 >= 1 覆盖全部真命中；
//   ④ 门内复核改为**从 UB 的 c0/c1/c2 平面取点**（v327 是回头做标量 GM 读）：
//      平面就是 DataCopy+Gather 搬进来的同一批 float（纯复制、无算术）⇒
//      `(c0[jj]-y0)^2 + (c1[jj]-y1)^2 [+ (c2[jj]-y2)^2]` 与
//      `RadiusDist2<DD,false>(a.x, base+jj, y0, y1, y2)` **操作数相同、运算次序相同**
//      ⇒ 逐位相同（含 NaN 分支：两侧都是 `!(d2 <= a.r2)` 这一种写法）；阈值仍是 a.r2；
//   ⑤ ignSame（全局号 j==i）、cnt 早退、空槽 (-1,-1)、RadiusPut 的归属过滤全部原样保留。
// 门控读法（**与排布无关**，第 139 炮 8/8 Pass 已证）：WholeReduceMax 每次 repeat 落 2 个元素
//   （值 + 索引位型）。两种 mask 形态（计数型 / 位型数组）× 两种落点（dense 2r / strided 8r）
//   **都发都读**，四读取 OR ⇒ 任一假设成立都不会漏命中，猜错的那组只会多开块。
#ifdef RADIUS_HAVE_VEC
using namespace AscendC;

constexpr int64_t VEC_CH  = 1024;              // x 块宽（点；64 的整数倍，与 v133 真机验证过的块宽一致）
constexpr int64_t VEC_REP = VEC_CH / 64;       // 每块 64 点 gate 个数
constexpr int64_t VEC_QB  = 32;                // 向量子批：一批查询共享一次跨流水排空 + gate 槽
constexpr int64_t VEC_QT  = 256;               // 查询瓦片：cnt/full/y 常驻 UB 的查询数（决定 x 流量分母）
constexpr int64_t VEC_GSL = 256;               // 每条查询独占的 gate 槽：A 组 [0,128) + B 组 [128,256)
constexpr float   VEC_FAR = 1.0e30f;           // 尾块未覆盖通道的填充（d2=inf ⇒ 指示=0 ⇒ 门关）

// [v327] 两处"本地无法验证、猜错就白掉一发"的真机语义做成**双假设 OR**（本包原样保留）：
//   ① `WholeReduceMax` 第三参是「计数形态标量」还是「位型数组」——两种都发一次（A 组 / B 组）；
//   ② 结果落点是 dense 的 `2r`（pinv 三处互证）还是 `8r`（v133 当初的读法）——两种偏移都读。
//   任一假设为真 ⇒ 该块必被打开；猜错的那一组只会**多开块**，不会漏命中。
// [v331] 第 139 炮已用 8/8 Pass 证明这组对冲可用 ⇒ 本发**一条都不删**（第 137/138 炮的教训）。
template <int DD>
__aicore__ inline void RadiusVecGateScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                         int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    const int64_t n = a.n;
    const int64_t kk = a.k;
    const float   r2s = a.r2 * 1.01f + 1e-30f;   // 预筛宽容阈（真命中的超集）
    const bool    canScan = (a.r > 0.0f) || (a.r2 > 0.0f);

    // ---- UB 静态布局（32 B 对齐；DD=3 时合计 74752 B = 73.0 KiB，见 NOTES §3）----
    uint32_t cur = 0u;
    const uint32_t oRaw = cur; cur += (uint32_t)(VEC_CH * DD * 4);
    const uint32_t oIdx = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oC0  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oC1  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oC2  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oD2  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oTT  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oGG  = cur; cur += (uint32_t)(VEC_QB * VEC_GSL * 4);
    // [v331] 二维瓦片的查询状态（只被**标量单元**读写，与向量平面不重叠 ⇒ 不需要跨流水 flag）
    const uint32_t oCnt = cur; cur += (uint32_t)(VEC_QT * 4);   // int32：本查询已填槽数
    const uint32_t oFul = cur; cur += (uint32_t)(VEC_QT * 4);   // int32：1 = 已满/整段空，跳过
    const uint32_t oY0  = cur; cur += (uint32_t)(VEC_QT * 4);   // 查询点 y（只读一次，瓦片内复用）
    const uint32_t oY1  = cur; cur += (uint32_t)(VEC_QT * 4);
    const uint32_t oY2  = cur; cur += (uint32_t)(VEC_QT * 4);

    LocalTensor<float>    raw(TPosition::VECCALC, oRaw, (uint32_t)(VEC_CH * DD));
    LocalTensor<uint32_t> idx(TPosition::VECCALC, oIdx, (uint32_t)VEC_CH);
    LocalTensor<float>    c0 (TPosition::VECCALC, oC0,  (uint32_t)VEC_CH);
    LocalTensor<float>    c1 (TPosition::VECCALC, oC1,  (uint32_t)VEC_CH);
    LocalTensor<float>    c2 (TPosition::VECCALC, oC2,  (uint32_t)VEC_CH);
    LocalTensor<float>    d2 (TPosition::VECCALC, oD2,  (uint32_t)VEC_CH);
    LocalTensor<float>    tt (TPosition::VECCALC, oTT,  (uint32_t)VEC_CH);
    LocalTensor<float>    gg (TPosition::VECCALC, oGG,  (uint32_t)(VEC_QB * VEC_GSL));
    LocalTensor<int32_t>  cnt(TPosition::VECCALC, oCnt, (uint32_t)VEC_QT);
    LocalTensor<int32_t>  ful(TPosition::VECCALC, oFul, (uint32_t)VEC_QT);
    LocalTensor<float>    yb0(TPosition::VECCALC, oY0,  (uint32_t)VEC_QT);
    LocalTensor<float>    yb1(TPosition::VECCALC, oY1,  (uint32_t)VEC_QT);
    LocalTensor<float>    yb2(TPosition::VECCALC, oY2,  (uint32_t)VEC_QT);

    // 块内字节偏移表（`Gather` 的 `srcOffset`/`srcBaseAddr` **都是字节域**：
    //   refs/others/code/op_kernel/linalg_pinv.cpp:63/67，pinv_pipeline.h:339 三处互证）。
    // [v327] 用**标量 SetValue** 造表（v133 的真机形态）；`CreateVecIndex`+`Muls` 版本
    //   在真机无处可验 ⇒ 继续不赌（它是纯省时项，1024 次标量写 ≈ 几 µs）。
    for (uint32_t e = 0; e < (uint32_t)VEC_CH; ++e) {
        idx.SetValue(e, e * (uint32_t)(DD * 4));
    }
    PipeBarrier<PIPE_ALL>();

    __gm__ float *xgp = reinterpret_cast<__gm__ float *>(a.x);
    GlobalTensor<float> gx;
    gx.SetGlobalBuffer(xgp);                 // 单参数形态：refs/ascendc-example-celu 实证

    // 块几何与查询瓦片无关 ⇒ 提到瓦片循环外
    const int64_t fullEnd = (n / VEC_CH) * VEC_CH;
    const bool    hasTail = (fullEnd < n);
    const int64_t nIter   = fullEnd / VEC_CH + (hasTail ? 1 : 0);

    // ===== 外层：查询瓦片（每瓦片只把自己那一批查询的 j 序扫一遍） =====
    for (int64_t qt = qs0; qt < qs1; qt += VEC_QT) {
        const int64_t nq = ((qs1 - qt) < VEC_QT) ? (qs1 - qt) : VEC_QT;
        int64_t remain = 0;
        for (int64_t q = 0; q < nq; ++q) {
            __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + (qt + q) * DD;
            yb0.SetValue((uint32_t)q, yf[0]);
            yb1.SetValue((uint32_t)q, yf[1]);
            yb2.SetValue((uint32_t)q, (DD == 3) ? yf[2] : 0.0f);
            cnt.SetValue((uint32_t)q, 0);
            // r <= 0 ⇒ 整段留空；kk <= 0 ⇒ 根本没有槽位（E = m*k = 0），两种都直接跳到收尾
            const bool f = (!canScan) || (kk <= 0);
            ful.SetValue((uint32_t)q, f ? 1 : 0);
            if (!f) { ++remain; }
        }
        // ===== 内层：x 分块（每块只从 GM 搬一次、解交错成 DD 条平面，服务本瓦片全部 nq 条查询）=====
        for (int64_t it = 0; it < nIter && remain > 0; ++it) {
            // [v327-fix] 块序**必须升序**（尾块最后）：本结构是"边搬边扫"，若把尾块提到最前，
            //   命中列表的写入次序就变成 [fullEnd,n) ++ [0,fullEnd)，而 `!seg` 的语义是 [0,n)
            //   **一次升序**（v325 已证）⇒ 会按 j 降序装槽 ⇒ 逐字节不等 ⇒ 用例 1/4 必 WA。
            const int64_t base = it * VEC_CH;
            const int64_t  valid = ((n - base) < VEC_CH) ? (n - base) : VEC_CH;
            const uint32_t nf    = (uint32_t)(valid * DD);
            // DataCopy 的 calCount 静默向下取整到 32 B（8 个 fp32）⇒ 向上补到 8 的倍数；
            //   补齐后仍落在 GM 张量最后一个 32 B 块内（GM 张量按 32 B 对齐分配）。v133 同形态、真机未报错。
            const uint32_t nf8 = (nf + 7u) & ~7u;
            DataCopy(raw, gx[(uint32_t)(base * DD)], nf8);
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
            // 平面先整段填 VEC_FAR：Gather 只覆盖 [0,valid) ⇒ 未覆盖通道 d2=inf ⇒ 指示=0 ⇒ 门必关
            Duplicate(c0, VEC_FAR, (uint32_t)VEC_CH);
            Duplicate(c1, VEC_FAR, (uint32_t)VEC_CH);
            if (DD == 3) { Duplicate(c2, VEC_FAR, (uint32_t)VEC_CH); }
            PipeBarrier<PIPE_V>();
            Gather(c0, raw, idx, 0u, (uint32_t)valid);      // 第 0 分量（基址 0 B）
            Gather(c1, raw, idx, 4u, (uint32_t)valid);      // 第 1 分量（基址 4 B）
            if (DD == 3) { Gather(c2, raw, idx, 8u, (uint32_t)valid); }
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE2>(0);   // WAR：下一块的 DataCopy 不得覆盖 raw（Gather 是 raw 最后读者）
            WaitFlag<HardEvent::V_MTE2>(0);

            // ---- 瓦片内按 VEC_QB 条一批：向量臂全算完 → 一次排空 → 标量臂复核 ----
            for (int64_t sub = 0; sub < nq; sub += VEC_QB) {
                const int64_t qb = ((nq - sub) < VEC_QB) ? (nq - sub) : VEC_QB;
                // ---- 向量臂：本批 qb 条查询一次算完，两组 gate 假设都落盘 ----
                SetFlag<HardEvent::S_V>(0);      // 上一批的标量 gate 读结束 → 本批向量写
                WaitFlag<HardEvent::S_V>(0);
                for (int64_t q = 0; q < qb; ++q) {
                    const uint32_t sq = (uint32_t)(sub + q);
                    if (ful.GetValue(sq) != 0) { continue; }     // 已满 ⇒ 连归约都不做
                    const float qy0 = yb0.GetValue(sq);
                    const float qy1 = yb1.GetValue(sq);
                    const float qy2 = (DD == 3) ? yb2.GetValue(sq) : 0.0f;
                    Adds(d2, c0, -qy0, (uint32_t)VEC_CH);
                    Mul(d2, d2, d2, (uint32_t)VEC_CH);
                    Adds(tt, c1, -qy1, (uint32_t)VEC_CH);
                    Mul(tt, tt, tt, (uint32_t)VEC_CH);
                    Add(d2, d2, tt, (uint32_t)VEC_CH);
                    if (DD == 3) {
                        Adds(tt, c2, -qy2, (uint32_t)VEC_CH);
                        Mul(tt, tt, tt, (uint32_t)VEC_CH);
                        Add(d2, d2, tt, (uint32_t)VEC_CH);
                    }
                    PipeBarrier<PIPE_V>();
                    // 指示向量 clamp(r2s - d2, 0, 1)：避开 Compare 的位压缩 mask（位序仓内无一手证据）
                    Muls(tt, d2, -1.0f, (uint32_t)VEC_CH);
                    Adds(tt, tt, r2s, (uint32_t)VEC_CH);
                    Maxs(tt, tt, 0.0f, (uint32_t)VEC_CH);
                    Mins(tt, tt, 1.0f, (uint32_t)VEC_CH);
                    PipeBarrier<PIPE_V>();
                    const int64_t gb = q * VEC_GSL;              // gate 槽按**子批内**局部号开
                    // A 组：pinv_pipeline.h:344 的**计数形态**标量 mask（逐字同构）
                    WholeReduceMax(gg[gb], tt, uint64_t(64), (uint8_t)VEC_REP, 1, 1, 8);
                    // B 组：v133 真机跑过的**位型数组** mask
                    uint64_t m64[2] = { ~0ull, 0ull };
                    WholeReduceMax(gg[gb + 128], tt, m64, (int32_t)VEC_REP, 1, 1, 8);
                }
                SetFlag<HardEvent::V_S>(0);
                WaitFlag<HardEvent::V_S>(0);

                // ---- 标量臂：只对"开门的 64 点块"做精确复核；点从 **UB 平面**取，不回 GM ----
                for (int64_t q = 0; q < qb; ++q) {
                    const uint32_t sq = (uint32_t)(sub + q);
                    if (ful.GetValue(sq) != 0) { continue; }
                    const int64_t i = qt + (int64_t)sq;
                    int64_t cq = (int64_t)cnt.GetValue(sq);
                    const float qy0 = yb0.GetValue(sq);
                    const float qy1 = yb1.GetValue(sq);
                    const float qy2 = (DD == 3) ? yb2.GetValue(sq) : 0.0f;
                    const int64_t gb = q * VEC_GSL;
                    for (int64_t rb = 0; rb < VEC_REP; ++rb) {
                        if (rb * 64 >= valid) { break; }
                        // 双假设 OR：{A,B} × {dense 2r, strided 8r}，任一 > 0 就开门
                        const float g00 = gg.GetValue((uint32_t)(gb + rb * 2));
                        const float g08 = gg.GetValue((uint32_t)(gb + rb * 8));
                        const float g10 = gg.GetValue((uint32_t)(gb + 128 + rb * 2));
                        const float g18 = gg.GetValue((uint32_t)(gb + 128 + rb * 8));
                        if (g00 <= 0.0f && g08 <= 0.0f && g10 <= 0.0f && g18 <= 0.0f) { continue; }
                        for (uint32_t e = 0; e < 64u; ++e) {
                            const int64_t jj = rb * 64 + (int64_t)e;
                            if (jj >= valid) { break; }
                            // [v327-fix2] **不许**用 `tt` 当逐点过滤器：`tt` 在块内被每条查询依次
                            //   覆盖，扫完只剩"最后一条未满查询"的指示向量 ⇒ 会把别人的真命中判掉 ⇒ WA。
                            //   （本地 4 条 fp32 !seg 用例构造性复现：74/196/327/1291 个 token 不等。）
                            const int64_t g = base + jj;
                            if (a.ignSame && g == i) { continue; }   // 全局自身配对剔除
                            // 精确复核 = RadiusDist2<DD,false> 的**同操作数同次序**版本，点取自 UB 平面
                            const float dx0 = c0.GetValue((uint32_t)jj) - qy0;
                            const float dx1 = c1.GetValue((uint32_t)jj) - qy1;
                            float dd = dx0 * dx0 + dx1 * dx1;
                            if (DD == 3) {
                                const float dx2 = c2.GetValue((uint32_t)jj) - qy2;
                                dd = dd + dx2 * dx2;
                            }
                            if (!(dd <= a.r2)) { continue; }
                            RadiusPut(a.o0, a.o1, i * kk + cq, i, g, a0, b0, a1, b1);
                            ++cq;
                            if (cq == kk) { ful.SetValue(sq, 1); --remain; break; }
                        }
                        if (cq == kk) { break; }
                    }
                    cnt.SetValue(sq, (int32_t)cq);
                }
            }
        }
        // 未填满的槽位写 (-1,-1)：只在 [cnt, k) 上写，与标量路径 `radius_done` 之后的循环逐槽等价
        for (int64_t q = 0; q < nq; ++q) {
            const int64_t cq = (int64_t)cnt.GetValue((uint32_t)q);
            const int64_t slot = (qt + q) * kk;
            for (int64_t c = cq; c < kk; ++c) {
                RadiusPut(a.o0, a.o1, slot + c, -1, -1, a0, b0, a1, b1);
            }
        }
    }
}
#endif  // RADIUS_HAVE_VEC
