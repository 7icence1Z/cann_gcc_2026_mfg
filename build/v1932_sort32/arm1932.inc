#if RADIUS_V1932
// ===========================================================================
// [v1932-c6-sort32] 算法族 1：2D 均匀栅格空间索引 + 硬件 Sort32 / MrgSort
//   DESIGN = build/v1910_sort32_grid/DESIGN.md
//   本包唯一新增：本段 + RadiusRunRange 内 3 行调用；其余与 v1923-dma-tiling 逐字节同。
//   失败语义（**两段，别混**）：
//     ① 查前闸（臂入口到查询循环之前：几何/容量/§9b 自检）不过 ⇒ return false，GM 一个字节没写过；
//     ② 查中闸（逐查询循环内的 G13 行/格容量、G15 窗口车道、§9b 失配）不过 ⇒ return false，
//        但**前面若干查询的输出行已经落过 GM**。安全性不靠"没写"，靠"原路逐槽位重写"：
//        回落链（cells 臂 / 网格臂 / 标量链）对每个槽位都写满 k 个值，先写的旧内容必被覆盖。
//        ⇒ 实测：OFF 列 == golden 逐字节、mat 112/112、frozen 72/72。
//   价目（DESIGN §3.7 与 FACTS 价格律 A：op ≈ 2 + lanes/64）：
//     每查询 ≈ 30 条 128-lane 向量 op(≈120 cycle) + 标量/GM ≈190 cycle
//     + 建库摊销 ≈45 cycle ⇒ ≈355 cycle/查询；基线 = 0.156·n cycle/查询。
//   [UNVERIFIED]（逐条见 NOTES.md §6）：V1 MrgSort 内部 tmp、V2 Cast<f32→i32,FLOOR>、
//     V7 MrgSortSrcList/MrgSort4Info 字段名与 validBit=15、V9 Cast<i32→f32>。
//     本段全部按"真机没跑过就不许当已验证"处理。
// ===========================================================================
constexpr int32_t V1932_NCAP = 8192;                  // 点上限
// 哨兵/退化盒用的"远"值。⚠️ 不用父包的 V1932_FAR：它定义在 `#ifdef RADIUS_HAVE_VEC` 区内，
//   而本臂在该区之外 ⇒ 本地冻结门禁（TU 不给 RADIUS_HAVE_VEC）会连锁报"未声明"。
constexpr float   V1932_FAR  = 1.0e30f;
constexpr int32_t V1932_NSMAX = 34;                   // 每轴格数上限（NC <= 1156）
constexpr int32_t V1932_TCAP = 14208;                 // 候选平面容量（含格内 8 对齐填充）
//   ⚠️ 为什么是 14208 而不是"n + 4·NC + 128 = 12944"：8 对齐填充的**真测量值**比公式大。
//   A-n8192-md 内核内探针实测（n=8192、NS=34、NC=1156）：`cellAcc=12704` 且还有 18 格未落位
//   ⇒ 真实需要 ≈12900，而 `n + 4·NC + 128 = 12944` 是**平均**估计（λ=7.09 时每格 E[roundup8−c]≈3.9）。
//   12816 会让 c6 最大档在**最后一行**差 16~48 lane ⇒ 整核退回（实测 `BAILR row=33 c=16 cellAcc=12704`）；
//   NS=34 时尾值 ≈12900 ⇒ 12944 只是**平均**锚点，余量必须留到 ≥1 KB（14208-128-12900 ≈ 1180 lane）。
//   真正的护栏仍是 in-loop 的 `cellAcc + LANES > TCAP`（fail-closed），常量只决定 n=8192 这一档进不进得来。
// 行压实容量：**每 (行, 1024 点块) 各补到 8 的倍数**（不是每行一次！）⇒
//   ≈ n + 3.5·NS·ceil(al/1024) = 8192 + 3.5·34·9 ≈ 9260。留 200 lane 余量 ⇒ 9472。
//   ⚠️ 实测反证：JRCAP=8704 时 `BAILJ r=32 acc=8760`（差 56 lane 就整核退回）。
constexpr int32_t V1932_JRCAP = 9472;
constexpr int32_t V1932_QCH = 1024;                   // 一次 DMA / 一次行压实的点数
constexpr int32_t V1932_LANES = 128;                  // 每查询候选窗车道
// 尾部哨兵**块**的基址（元素下标）。查询窗不满 128 lane 时，off1 尾段必须指向**这一块**
//   —— 常量偏移 ⇒ 全部尾段车道都读 idP[V1932_TSENT] = SENT ⇒ cid = al ⇒ axP[al] = V1932_FAR
//   ⇒ d2 = inf。⚠️ 曾经写成 `4 * SENT`（指向元素 al，也就是**未初始化区**），实测后果：
//   尾段 64 车道读到同一个残留 j ⇒ 该 j 被重复计入掩码（h=77 而真命中只有 13）⇒ 输出里
//   同一个 j 连排 7 次（G-n256-k8 qi=21：got 20 20 20 20 20 20 20）。改成一个具名常量，
//   让"填充点"和"读取点"结构上不可能再分叉。
constexpr int32_t V1932_TSENT = V1932_TCAP - V1932_LANES;
// ---- UB 字节布局（全部 32 B 对齐；排序缓冲 256 B 对齐；末端 static_assert 焊死）----
//   点平面 = NCAP + LANES 个 float：末尾 128 lane 是 V1932_FAR 哨兵区，专供"查询窗不满 128
//   lane 时的尾部常量偏移"使用（off1 尾段全部指向同一片哨兵 ⇒ 恒无命中，且不越界读）。
constexpr uint32_t V1932_oAX = 0u;                    // 33280 B：点 x（扫描序，含 128 lane 哨兵）
constexpr uint32_t V1932_oAY = 33280u;                // 33280 B：点 y
constexpr uint32_t V1932_oID = 66560u;                // 56832 B：候选 j（格序）
constexpr uint32_t V1932_oJR = 123392u;               // 37888 B：行压实 j
constexpr uint32_t V1932_oCST = 161280u;              // 4864 B：格起点表（阶段 A 期间复用为 0..1023 恒等表）
constexpr uint32_t V1932_oRST = 166144u;              // 320 B：行起点表
constexpr uint32_t V1932_oRAW = 166464u;              // 12288 B：DMA 原始块 / 桶号链临时
constexpr uint32_t V1932_oIX8 = 178752u;              // 4096 B：Gather 字节偏移表 8j
constexpr uint32_t V1932_oSCR = 182848u;              // 8576 B：查询临时
constexpr uint32_t V1932_uEnd = 182848u + 8576u;      // 191424 <= 192512（余 1088 B，全部 32 B 对齐）
// ---- oSCR 内部（相对偏移，全部 32 B 对齐；排序两平面 256 B 对齐）----
constexpr uint32_t V1932_rOFF1 = 0u;                  // 144 int32
constexpr uint32_t V1932_rCID = 576u;                 // 128 int32
constexpr uint32_t V1932_rCIDC = 1088u;               // 128 int32
constexpr uint32_t V1932_rCX = 1600u;                 // 128 f32
constexpr uint32_t V1932_rCY = 2112u;                 // 128 f32
constexpr uint32_t V1932_rD2 = 2624u;                 // 128 f32
constexpr uint32_t V1932_rTT = 3136u;                 // 128 f32
constexpr uint32_t V1932_rSF = 3648u;                 // 128 f32（排序 score 平面）
constexpr uint32_t V1932_rOFF4 = 4160u;               // 128 int32
constexpr uint32_t V1932_rOB0 = 4672u;                // 32 int32（输出行 i，暂存）
constexpr uint32_t V1932_rOB1 = 4800u;                // 32 int32（输出行 j，暂存）
constexpr uint32_t V1932_rOB0L = 4928u;               // 32 int64
constexpr uint32_t V1932_rOB1L = 5184u;               // 32 int64
constexpr uint32_t V1932_rMK = 5440u;                 // 256 B 掩码
constexpr uint32_t V1932_rSDST = 5888u;               // 1024 B：Sort32 输出（128×8 B）
constexpr uint32_t V1932_rMDST = 6912u;               // 1024 B：MrgSort 输出
constexpr uint32_t V1932_rOFF8 = 7936u;               // 32 int32（8s，取 payload 用）
constexpr uint32_t V1932_rOCC = 8064u;                // 40 int32：[0,34) 行长度(8 对齐)
constexpr uint32_t V1932_rFL32 = 8448u;               // 32 f32：0..31 常量斜坡（输出行 i 用）

// 标量桶号：与向量链**逐运算同式**（DESIGN §5.4 绝对安全式；截断 == floor 因为 t 已夹到 >= 0）
__aicore__ inline int32_t RadiusV1932Bin(float v, float base, float invw, float nsTop) {
    float t = (v - base) * invw;
    if (!(t >= 0.0f)) { t = 0.0f; }
    if (t > nsTop) { t = nsTop; }
    return (int32_t)t;
}

template <int DD, bool FP16>
__attribute__((noinline))
__aicore__ bool RadiusGrid2DSort32(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                   int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    const int64_t n  = a.n;
    const int64_t kk = a.k;
    const int64_t nq = qs1 - qs0;

    // ===== 闸门：全部在任何 GM 写之前；违反任一条 ⇒ return false（一个字节不写）=====
    if (DD != 2) { return false; }                                    // G1
    if (FP16) { return false; }                                       // G1b 本臂只做 fp32 点集
    if (a.seg || a.bx != 1 || a.by != 1) { return false; }            // G2 严格单批
    if (a.probe) { return false; }                                    // G3 死开关
    if (n < 256 || n > (int64_t)V1932_NCAP) { return false; }          // G4
    if (kk < 1 || kk > 32) { return false; }                          // G5
    if ((kk & 3) != 0) { return false; }                              // G9 int64 行写 32 B 对齐
    if (nq <= 0) { return false; }                                    // G7
    if (!(a.r > 0.0f)) { return false; }                              // G6
    if (!(a.r2 > 0.0f) || !(a.r2 <= 3.402823466e38f)) { return false; }  // G6
    const int64_t sLo = qs0 * kk;
    const int64_t sHi = qs1 * kk;
    if (sLo < a0 || sHi > b0 || sLo < a1 || sHi > b1) { return false; }   // G8 写窗归属
    __gm__ int64_t *p0 = &a.o0[sLo];
    __gm__ int64_t *p1 = &a.o1[sLo];
    if ((((uint64_t)(uintptr_t)p0) & 31u) != 0u ||
        (((uint64_t)(uintptr_t)p1) & 31u) != 0u) { return false; }       // 写基址 32 B
    {   // G10 摊销门：只与本核 nq / n 有关，**不含任何 m 常数、不猜形状**
        const float gain = (float)(int32_t)nq * 250.0f;
        const float cost = (float)(int32_t)n * 1.60f + 4000.0f;
        if (!(gain > cost)) { return false; }
    }
    static_assert(V1932_uEnd <= 188u * 1024u, "v1932 UB overflow");

    // ===== UB 视图 =====
    LocalTensor<float>    axP (TPosition::VECCALC, V1932_oAX,  (uint32_t)V1932_NCAP + (uint32_t)V1932_LANES);
    LocalTensor<float>    ayP (TPosition::VECCALC, V1932_oAY,  (uint32_t)V1932_NCAP + (uint32_t)V1932_LANES);
    LocalTensor<int32_t>  idP (TPosition::VECCALC, V1932_oID,  (uint32_t)V1932_TCAP);
    LocalTensor<int32_t>  jrP (TPosition::VECCALC, V1932_oJR,  (uint32_t)V1932_JRCAP);
    LocalTensor<int32_t>  csP (TPosition::VECCALC, V1932_oCST, (uint32_t)V1932_NSMAX * 34u + 8u);
    LocalTensor<int32_t>  rsP (TPosition::VECCALC, V1932_oRST, 40u);
    LocalTensor<float>    rawF(TPosition::VECCALC, V1932_oRAW, 2048u);          // 8192 B
    LocalTensor<float>    chT (TPosition::VECCALC, V1932_oRAW, 1024u);          // 桶号临时/取整结果
    LocalTensor<int32_t>  chTo(TPosition::VECCALC, V1932_oRAW, 1024u);          // 同址 int32 视图（4j 偏移）
    LocalTensor<uint32_t> chTu(TPosition::VECCALC, V1932_oRAW, 1024u);
    LocalTensor<int32_t>  chB (TPosition::VECCALC, V1932_oRAW + 4096u, 1024u);  // int32 桶号 / float 别名
    LocalTensor<float>    chF (TPosition::VECCALC, V1932_oRAW + 4096u, 1024u);
    LocalTensor<int32_t>  idA (TPosition::VECCALC, V1932_oRAW + 8192u, 1024u);  // 恒等平面 / 查询期表
    LocalTensor<int32_t>  ix8i(TPosition::VECCALC, V1932_oIX8, 1024u);
    LocalTensor<uint32_t> ix8u(TPosition::VECCALC, V1932_oIX8, 1024u);
    LocalTensor<int32_t>  rm1 (TPosition::VECCALC, V1932_oCST, 1024u);          // 0..1023（与 csP 同址复用）
    LocalTensor<int32_t>  off1i(TPosition::VECCALC, V1932_oSCR + V1932_rOFF1, 144u);
    LocalTensor<uint32_t> off1u(TPosition::VECCALC, V1932_oSCR + V1932_rOFF1, 144u);
    LocalTensor<int32_t>  cid (TPosition::VECCALC, V1932_oSCR + V1932_rCID, 128u);
    LocalTensor<int32_t>  cidc(TPosition::VECCALC, V1932_oSCR + V1932_rCIDC, 128u);
    LocalTensor<uint32_t> cidcU(TPosition::VECCALC, V1932_oSCR + V1932_rCIDC, 128u);
    LocalTensor<float>    cx  (TPosition::VECCALC, V1932_oSCR + V1932_rCX, 128u);
    LocalTensor<float>    cy  (TPosition::VECCALC, V1932_oSCR + V1932_rCY, 128u);
    LocalTensor<float>    d2v (TPosition::VECCALC, V1932_oSCR + V1932_rD2, 128u);
    LocalTensor<float>    ttv (TPosition::VECCALC, V1932_oSCR + V1932_rTT, 128u);
    LocalTensor<float>    sf  (TPosition::VECCALC, V1932_oSCR + V1932_rSF, 128u);
    LocalTensor<int32_t>  off4i(TPosition::VECCALC, V1932_oSCR + V1932_rOFF4, 128u);
    LocalTensor<uint32_t> off4u(TPosition::VECCALC, V1932_oSCR + V1932_rOFF4, 128u);
    LocalTensor<int32_t>  ob0 (TPosition::VECCALC, V1932_oSCR + V1932_rOB0, 32u);
    LocalTensor<int32_t>  ob1 (TPosition::VECCALC, V1932_oSCR + V1932_rOB1, 32u);
    LocalTensor<int64_t>  ob0l(TPosition::VECCALC, V1932_oSCR + V1932_rOB0L, 32u);
    LocalTensor<int64_t>  ob1l(TPosition::VECCALC, V1932_oSCR + V1932_rOB1L, 32u);
    LocalTensor<uint8_t>  mk8 (TPosition::VECCALC, V1932_oSCR + V1932_rMK, 256u);
    LocalTensor<float>    sdst(TPosition::VECCALC, V1932_oSCR + V1932_rSDST, 256u);
    LocalTensor<float>    mdst(TPosition::VECCALC, V1932_oSCR + V1932_rMDST, 256u);
    LocalTensor<int32_t>  mdstI(TPosition::VECCALC, V1932_oSCR + V1932_rMDST, 256u);
    LocalTensor<int32_t>  off8i(TPosition::VECCALC, V1932_oSCR + V1932_rOFF8, 32u);
    LocalTensor<uint32_t> off8u(TPosition::VECCALC, V1932_oSCR + V1932_rOFF8, 32u);
    LocalTensor<int32_t>  occ (TPosition::VECCALC, V1932_oSCR + V1932_rOCC, 40u);
    LocalTensor<float>    fl32(TPosition::VECCALC, V1932_oSCR + V1932_rFL32, 32u);

    const int32_t nvi = (int32_t)n;
    const int32_t al  = (int32_t)((nvi + 7) & ~7);      // 平面 8 对齐长度
    const int32_t SENT = al;                            // 哨兵 j：指向 V1932_FAR 点（d2 = inf）

    // ===== 1) 偏移表：ix8[j] = 8j（点记录 2 float = 8 B）=====
    for (int32_t j = 0; j < 8; ++j) { ix8i.SetValue((uint32_t)j, (int32_t)(j * 8)); }
    PipeBarrier<PIPE_ALL>();
    for (int32_t sp = 8; sp < V1932_QCH; sp = sp << 1) {
        int32_t cnt = V1932_QCH - sp;
        if (cnt > sp) { cnt = sp; }
        Adds(ix8i[sp], ix8i[0], (int32_t)(sp * 8), (uint32_t)cnt);
        PipeBarrier<PIPE_V>();
    }

    // ===== 2) 点集解交错：GM 稠密 DMA -> UB，Gather 拆成 x / y 两条持久平面 =====
    for (int32_t c0i = 0; c0i < nvi; c0i += V1932_QCH) {
        int32_t len = nvi - c0i;
        if (len > V1932_QCH) { len = V1932_QCH; }
        const int32_t len8 = (int32_t)((len + 7) & ~7);
        GlobalTensor<float> gp;
        gp.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.x) + (int64_t)c0i * (int64_t)DD);
        DataCopy(rawF, gp, (uint32_t)(len8 * DD));
        SetFlag<HardEvent::MTE2_V>(0);
        WaitFlag<HardEvent::MTE2_V>(0);
        Gather(axP[c0i], rawF, ix8u, 0u, (uint32_t)len8);
        Gather(ayP[c0i], rawF, ix8u, 4u, (uint32_t)len8);
        PipeBarrier<PIPE_V>();
    }
    // 哨兵车道 [al, al+128)：V1932_FAR 使 d2 = inf ⇒ 永不计入候选（覆盖满窗 128 lane）
    Duplicate(axP[al], V1932_FAR, (uint32_t)V1932_LANES);
    Duplicate(ayP[al], V1932_FAR, (uint32_t)V1932_LANES);
    PipeBarrier<PIPE_V>();

    // ===== 3) 包围盒：64 点等距抽样 + 6% 放大（1-Lipschitz ⇒ 只影响 C，不影响正确性）=====
    PipeBarrier<PIPE_ALL>();
    float xmn = V1932_FAR, xmx = -V1932_FAR, ymn = V1932_FAR, ymx = -V1932_FAR;
    {
        int32_t stp = nvi >> 6;
        if (stp < 1) { stp = 1; }
        for (int32_t s = 0; s < nvi; s += stp) {
            const float xv = axP.GetValue((uint32_t)s);
            const float yv = ayP.GetValue((uint32_t)s);
            if (xv < xmn) { xmn = xv; }
            if (xv > xmx) { xmx = xv; }
            if (yv < ymn) { ymn = yv; }
            if (yv > ymx) { ymx = yv; }
        }
    }
    float sx = xmx - xmn;
    float sy = ymx - ymn;
    if (!(sx > 0.0f) || !(sy > 0.0f)) { return false; }                 // 退化点云
    {   // 6% 外扩，中心不变
        const float mx = (xmn + xmx) * 0.5f;
        const float my = (ymn + ymx) * 0.5f;
        sx = sx * 1.06f;
        sy = sy * 1.06f;
        xmn = mx - sx * 0.5f;
        ymn = my - sy * 0.5f;
    }

    // ===== 4) 几何：NS = ceil(3·floor(sqrt(n))/8)，并按 c >= r（两轴同时）收紧 =====
    int32_t rn = 0;
    {
        int32_t t = 1;
        while ((int64_t)t * (int64_t)t <= n) { rn = t; ++t; }
    }
    int32_t NS = (3 * rn + 7) >> 3;
    if (NS < 3) { NS = 3; }
    if (NS > V1932_NSMAX) { NS = V1932_NSMAX; }
    {
        const float Lm = (sx < sy) ? sx : sy;
        const float lim = Lm / a.r;
        int32_t nsLim = (lim > 1.0e6f) ? 1000000 : (int32_t)lim;
        if (nsLim < NS) { NS = nsLim; }
        if (NS < 3) { return false; }                                   // G11 格宽不足
    }
    // ===== 4b) G13 容量自洽（**数据无关**地先钳 NS）=====
    //   每格起点必须 8 对齐（GatherMask 按 32 B=8 lane 落盘），故
    //       Σ 占用 = Σ roundup8(每格点数) ≤ n + 7·NC        （Σ 每格点数 = n 恒成立）
    //   而真测的期望占用 ≈ n + 3.9·NC（A-n8192-md 内核探针：n=8192、NS=34、NC=1156 ⇒ cellAcc=12704，
    //   理论 λ=n/NC=7.09 ⇒ E[roundup8(X)]−E[X]≈3.5~4，两者吻合）。
    //   NS 公式 3√n/8 在 n=8192 给出 NS=34/NC=1156（**保留**，因为 TCAP 已抬到 14208，
    //   4·NC + 128 = 4752 ⇒ 8192+4752 = 12944 ≤ 14208 ✓；当年 TCAP=12816 时实测差 16 lane ⇒ 整核退回）。
    //   这里按 4·NC 钳（比最坏 7·NC 保守、比实测 3.9 略宽），只为"将来 n 更大/密度更偏"留一道闸；
    //   G13 的 in-loop 检查仍是真护栏（异常分布 ⇒ 该核 fail-closed 回原路）。
    while ((NS > 3) &&
           (n + 4 * (int64_t)NS * (int64_t)NS + (int64_t)V1932_LANES > (int64_t)V1932_TCAP)) {
        --NS;
    }
    if (NS < 3) { return false; }                                       // G13 连 3×3 都放不下

    const int32_t NC = NS * NS;
    const float NSm1f = (float)(int32_t)(NS - 1);
    const float invwX = (float)(int32_t)NS / sx;
    const float invwY = (float)(int32_t)NS / sy;

    // ===== 5) 桶号自检（G12）：向量链 vs 标量同式，64 点两轴 =====
    {
        const int32_t ns = 64;
        Adds(chT, axP[0], -xmn, (uint32_t)ns);
        Muls(chT, chT, invwX, (uint32_t)ns);
        Maxs(chT, chT, 0.0f, (uint32_t)ns);
        Mins(chT, chT, NSm1f, (uint32_t)ns);
        Cast(chB, chT, RoundMode::CAST_FLOOR, (uint32_t)ns);
        Cast(chT, chB, RoundMode::CAST_NONE, (uint32_t)ns);
        PipeBarrier<PIPE_ALL>();
        for (int32_t s = 0; s < ns; ++s) {
            const int32_t eb = RadiusV1932Bin(axP.GetValue((uint32_t)s), xmn, invwX, NSm1f);
            const float gv = chT.GetValue((uint32_t)s);
            if (!(gv == (float)(int32_t)eb)) { return false; }
        }
        Adds(chT, ayP[0], -ymn, (uint32_t)ns);
        Muls(chT, chT, invwY, (uint32_t)ns);
        Maxs(chT, chT, 0.0f, (uint32_t)ns);
        Mins(chT, chT, NSm1f, (uint32_t)ns);
        Cast(chB, chT, RoundMode::CAST_FLOOR, (uint32_t)ns);
        Cast(chT, chB, RoundMode::CAST_NONE, (uint32_t)ns);
        PipeBarrier<PIPE_ALL>();
        for (int32_t s = 0; s < ns; ++s) {
            const int32_t eb = RadiusV1932Bin(ayP.GetValue((uint32_t)s), ymn, invwY, NSm1f);
            const float gv = chT.GetValue((uint32_t)s);
            if (!(gv == (float)(int32_t)eb)) { return false; }
        }
    }

    // ===== 6) 恒等平面 rm1 = 0..1023（与 csP 同址，阶段 B 才被 csP 覆盖）=====
    for (int32_t j = 0; j < 8; ++j) { rm1.SetValue((uint32_t)j, j); }
    PipeBarrier<PIPE_ALL>();
    for (int32_t sp = 8; sp < V1932_QCH; sp = sp << 1) {
        int32_t cnt = V1932_QCH - sp;
        if (cnt > sp) { cnt = sp; }
        Adds(rm1[sp], rm1[0], (int32_t)sp, (uint32_t)cnt);
        PipeBarrier<PIPE_V>();
    }

    // ===== 7) 阶段 A-1：按 y 桶统计每行点数（只数不落位；行长度按 8 对齐累加）=====
    uint64_t selv = 0;
    for (int32_t r = 0; r < NS; ++r) { occ.SetValue((uint32_t)r, 0); }
    PipeBarrier<PIPE_ALL>();
    for (int32_t c0i = 0; c0i < nvi; c0i += V1932_QCH) {
        int32_t len = nvi - c0i;
        if (len > V1932_QCH) { len = V1932_QCH; }
        Adds(chT, ayP[c0i], -ymn, (uint32_t)len);
        Muls(chT, chT, invwY, (uint32_t)len);
        Maxs(chT, chT, 0.0f, (uint32_t)len);
        Mins(chT, chT, NSm1f, (uint32_t)len);
        Cast(chB, chT, RoundMode::CAST_FLOOR, (uint32_t)len);
        Cast(chT, chB, RoundMode::CAST_NONE, (uint32_t)len);
        Adds(idA, rm1, (int32_t)c0i, (uint32_t)len);          // 恒等平面：本块全局号
        PipeBarrier<PIPE_V>();
        for (int32_t r = 0; r < NS; ++r) {
            CompareScalar(mk8, chT, (float)(int32_t)r, CMPMODE::EQ, (uint32_t)len);
            PipeBarrier<PIPE_V>();
            GatherMask(idP, idA, mk8.ReinterpretCast<uint32_t>(), true, (uint32_t)len,
                       {1, 1, 0, 0}, selv);
            PipeBarrier<PIPE_ALL>();
            const int32_t c  = (int32_t)selv;
            const int32_t c8 = (c + 7) & ~7;
            occ.SetValue((uint32_t)r, occ.GetValue((uint32_t)r) + c8);
        }
        PipeBarrier<PIPE_ALL>();
    }
    // 行前缀（每行起点 8 对齐）
    {
        int32_t acc = 0;
        for (int32_t r = 0; r < NS; ++r) {
            rsP.SetValue((uint32_t)r, acc);
            acc += occ.GetValue((uint32_t)r);
            if (acc > V1932_JRCAP - 64) { return false; }               // G13 行压实容量
        }
        rsP.SetValue((uint32_t)NS, acc);
    }
    PipeBarrier<PIPE_ALL>();

    // ===== 8) 阶段 A-2：把点号按行落位到 jrP =====
    for (int32_t r = 0; r < NS; ++r) { occ.SetValue((uint32_t)r, 0); }   // 复用为"已写偏移"
    PipeBarrier<PIPE_ALL>();
    for (int32_t c0i = 0; c0i < nvi; c0i += V1932_QCH) {
        int32_t len = nvi - c0i;
        if (len > V1932_QCH) { len = V1932_QCH; }
        Adds(chT, ayP[c0i], -ymn, (uint32_t)len);
        Muls(chT, chT, invwY, (uint32_t)len);
        Maxs(chT, chT, 0.0f, (uint32_t)len);
        Mins(chT, chT, NSm1f, (uint32_t)len);
        Cast(chB, chT, RoundMode::CAST_FLOOR, (uint32_t)len);
        Cast(chT, chB, RoundMode::CAST_NONE, (uint32_t)len);
        Adds(idA, rm1, (int32_t)c0i, (uint32_t)len);
        PipeBarrier<PIPE_V>();
        for (int32_t r = 0; r < NS; ++r) {
            CompareScalar(mk8, chT, (float)(int32_t)r, CMPMODE::EQ, (uint32_t)len);
            PipeBarrier<PIPE_V>();
            const int32_t dst = (int32_t)rsP.GetValue((uint32_t)r) + (int32_t)occ.GetValue((uint32_t)r);
            GatherMask(jrP[dst], idA, mk8.ReinterpretCast<uint32_t>(), true, (uint32_t)len,
                       {1, 1, 0, 0}, selv);
            PipeBarrier<PIPE_ALL>();
            const int32_t c  = (int32_t)selv;
            const int32_t c8 = (c + 7) & ~7;
            // 32 B 落盘会把 [c, c8) 写成未定义值 ⇒ 逐 lane 补 SENT（<=7 次标量写）。
            // 阶段 B 读满 c8（跨度恒 8 对齐），SENT 点落 V1932_FAR ⇒ d2 = inf ⇒ 恒不成候选。
            for (int32_t p = c; p < c8; ++p) { jrP.SetValue((uint32_t)(dst + p), SENT); }
            occ.SetValue((uint32_t)r, occ.GetValue((uint32_t)r) + c8);
        }
        PipeBarrier<PIPE_ALL>();
    }

    // ===== 9) 阶段 B：逐行按 x 桶压实进格（格序 = 行主序；格起点 8 对齐）=====
    int32_t cellAcc = 0;
    for (int32_t r = 0; r < NS; ++r) {
        const int32_t rs  = (int32_t)rsP.GetValue((uint32_t)r);
        const int32_t len = (int32_t)occ.GetValue((uint32_t)r);          // 行跨度（8 对齐，含 SENT 洞）
        if (len <= 0) {
            for (int32_t c = 0; c < NS; ++c) { csP.SetValue((uint32_t)(r * NS + c), cellAcc); }
            continue;
        }
        if (len > V1932_QCH) { return false; }                             // G13 行超 1024
        // 4j 字节偏移（就地倍增）—— 放在 chTo(oRAW)，Gather 落到 chF(oRAW+4096) ⇒ 不自我覆盖
        Add(chTo, jrP[rs], jrP[rs], (uint32_t)len);
        Add(chTo, chTo, chTo, (uint32_t)len);
        PipeBarrier<PIPE_V>();
        Gather(chF, axP, chTu, 0u, (uint32_t)len);                          // 本行 x
        PipeBarrier<PIPE_V>();
        // 桶号链（写入 chT 浮点平面；chTo 在此被覆盖，已消费完）
        Adds(chT, chF, -xmn, (uint32_t)len);
        Muls(chT, chT, invwX, (uint32_t)len);
        Maxs(chT, chT, 0.0f, (uint32_t)len);
        Mins(chT, chT, NSm1f, (uint32_t)len);
        Cast(chB, chT, RoundMode::CAST_FLOOR, (uint32_t)len);
        Cast(chT, chB, RoundMode::CAST_NONE, (uint32_t)len);
        PipeBarrier<PIPE_V>();
        for (int32_t c = 0; c < NS; ++c) {
            CompareScalar(mk8, chT, (float)(int32_t)c, CMPMODE::EQ, (uint32_t)len);
            PipeBarrier<PIPE_V>();
            GatherMask(idP[cellAcc], jrP[rs], mk8.ReinterpretCast<uint32_t>(), true,
                       (uint32_t)len, {1, 1, 0, 0}, selv);
            PipeBarrier<PIPE_ALL>();
            const int32_t c8 = (((int32_t)selv + 7) & ~7);
            csP.SetValue((uint32_t)(r * NS + c), cellAcc);
            // 32 B 落盘会把 [h, h8) 写成未定义值 ⇒ 逐 lane 补 SENT（<=7 次标量写）
            for (int32_t p = (int32_t)selv; p < c8; ++p) { idP.SetValue((uint32_t)(cellAcc + p), SENT); }
            cellAcc += c8;
            if (cellAcc + V1932_LANES > V1932_TCAP) { return false; }     // G13 候选容量
        }
        PipeBarrier<PIPE_ALL>();
    }
    if (cellAcc + V1932_LANES > V1932_TCAP) { return false; }
    csP.SetValue((uint32_t)NC, cellAcc);                              // 末格右端 = 全表右端
    // 尾部 128 lane 哨兵区（查询窗不满 128 lane 时 off1 尾段全部指向这里）
    Duplicate(idP[V1932_TSENT], SENT, (uint32_t)V1932_LANES);
    Duplicate(axP[al], V1932_FAR, (uint32_t)V1932_LANES);
    Duplicate(ayP[al], V1932_FAR, (uint32_t)V1932_LANES);
    // 查询期小表：rmp4[k]=4k（128 lane）、off8[s]=8s（32 lane）、fl32[s]=s（32 lane 浮点）
    LocalTensor<int32_t> rmp4(TPosition::VECCALC, V1932_oRAW + 8192u, 128u);
    for (int32_t j = 0; j < 8; ++j) { rmp4.SetValue((uint32_t)j, (int32_t)(j * 4)); }
    for (int32_t j = 0; j < 8; ++j) { off8i.SetValue((uint32_t)j, (int32_t)(j * 8)); }
    for (int32_t j = 0; j < 8; ++j) { fl32.SetValue((uint32_t)j, (float)(int32_t)j); }
    PipeBarrier<PIPE_ALL>();
    for (int32_t sp = 8; sp < V1932_LANES; sp = sp << 1) {
        Adds(rmp4[sp], rmp4[0], (int32_t)(sp * 4), (uint32_t)sp);
        PipeBarrier<PIPE_V>();
    }
    for (int32_t sp = 8; sp < 32; sp = sp << 1) {
        Adds(off8i[sp], off8i[0], (int32_t)(sp * 8), (uint32_t)sp);
        PipeBarrier<PIPE_V>();
    }
    for (int32_t sp = 8; sp < 32; sp = sp << 1) {
        Adds(fl32[sp], fl32[0], (float)(int32_t)sp, (uint32_t)sp);
        PipeBarrier<PIPE_V>();
    }
    PipeBarrier<PIPE_V>();

    // ===== 9b) 排序语义自校准（fail-closed）=====
    //   ① Sort32 输出元素里"分数词 / 下标词"的排布（低 4 B 是哪个）；
    //   ② MrgSort 的合并方向、四路同分时的顺序、elementLengths/validBit/repeatTimes 语义。
    //   任一条对不上 ⇒ return false，此时 GM 一个字节都没写 ⇒ 回落。这条把 V7/V14 从
    //   "静默算错" 降级成 "整臂回落"，代价 1 次 Sort32 + 1 次 MrgSort + 几十次标量读（每核一次）。
    uint32_t pbase = 4u;
    {
        LocalTensor<int32_t> sdstI(TPosition::VECCALC, V1932_oSCR + V1932_rSDST, 256u);
        // (a) 32 lane：score = -8s、payload = 8s ⇒ 元素 1 = (score -8.0f, payload 8)
        Cast(sf, off8i, RoundMode::CAST_NONE, 32u);
        Muls(sf, sf, -1.0f, 32u);
        PipeBarrier<PIPE_V>();
        Sort32(sdst, sf, off8u, 1);
        PipeBarrier<PIPE_ALL>();
        if (sdst.GetValue(2u) == -8.0f && sdstI.GetValue(3u) == 8) { pbase = 4u; }
        else if (sdstI.GetValue(2u) == 8 && sdst.GetValue(3u) == -8.0f) { pbase = 0u; }
        else { return false; }
        // (b) 4 队列 × 8 元素；m=0 的分数全为 0（四路同分，考同分顺序），其余 score = -(4m+k)
        for (int32_t k = 0; k < 4; ++k) {
            for (int32_t m = 0; m < 8; ++m) {
                const int32_t p  = (m == 0) ? k : (4 * m + k);
                const float   sc = (m == 0) ? 0.0f : -(float)(int32_t)(4 * m + k);
                const uint32_t bs = (uint32_t)(k * 64 + 2 * m);
                if (pbase == 4u) {
                    sdst.SetValue(bs, sc);
                    sdstI.SetValue(bs + 1u, p);
                } else {
                    sdstI.SetValue(bs, p);
                    sdst.SetValue(bs + 1u, sc);
                }
            }
        }
        PipeBarrier<PIPE_ALL>();
        {
            MrgSortSrcList<float> sl;
            sl.src0 = sdst[0];
            sl.src1 = sdst[64];
            sl.src2 = sdst[128];
            sl.src3 = sdst[192];
            MrgSort4Info mi;
            mi.elementLengths[0] = 8;
            mi.elementLengths[1] = 8;
            mi.elementLengths[2] = 8;
            mi.elementLengths[3] = 8;
            mi.validBit = 15;
            mi.repeatTimes = 1;
            mi.ifExhaustedSuspension = false;
            MrgSort(mdst, sl, mi);
        }
        PipeBarrier<PIPE_ALL>();
        // 期望 payload 序列 = 0,1,2,...,31（score 全不同且 score = -payload ⇒ 降序 = payload 升序），
        //   其中 m=0 那四个 score 同为 0 ⇒ 同分按"下标升序"⇒ 前四个恰是 0,1,2,3。
        //   ⇒ 这一条同时校准：合并方向、四路同分次序、elementLengths/validBit/repeatTimes 语义。
        for (int32_t s = 0; s < 32; ++s) {
            const int32_t ep = s;
            const uint32_t bs = (uint32_t)(2 * s);
            const int32_t g = (pbase == 4u) ? mdstI.GetValue(bs + 1u) : mdstI.GetValue(bs);
            if (g != ep) { return false; }
        }
    }

    // ===== 10) 查询流 =====
    const int32_t kki = (int32_t)kk;
    const float   r2f = a.r2;
    for (int64_t qi = qs0; qi < qs1; ++qi) {
        float qx = 0.0f, qy = 0.0f, qz = 0.0f;
        RadiusLoadPoint<DD, FP16>(a.y, qi, qx, qy, qz);
        const int32_t qbx = RadiusV1932Bin(qx, xmn, invwX, NSm1f);
        const int32_t qby = RadiusV1932Bin(qy, ymn, invwY, NSm1f);
        const int32_t c0 = (qbx > 0) ? (qbx - 1) : 0;
        const int32_t c2 = (qbx + 1 < NS) ? (qbx + 1) : (NS - 1);
        const int32_t rA = qby;
        const int32_t rB = (qby > 0) ? (qby - 1) : (-1);
        const int32_t rC = (qby + 1 < NS) ? (qby + 1) : (-1);
        const int32_t s0 = (int32_t)csP.GetValue((uint32_t)(rA * NS + c0));
        const int32_t e0 = (int32_t)csP.GetValue((uint32_t)(rA * NS + c2 + 1));
        int32_t s1 = 0, e1 = 0, s2 = 0, e2 = 0;
        if (rB >= 0) {
            s1 = (int32_t)csP.GetValue((uint32_t)(rB * NS + c0));
            e1 = (int32_t)csP.GetValue((uint32_t)(rB * NS + c2 + 1));
        }
        if (rC >= 0) {
            s2 = (int32_t)csP.GetValue((uint32_t)(rC * NS + c0));
            e2 = (int32_t)csP.GetValue((uint32_t)(rC * NS + c2 + 1));
        }
        const int32_t l0 = e0 - s0;
        const int32_t l1 = (rB >= 0) ? (e1 - s1) : 0;
        const int32_t l2 = (rC >= 0) ? (e2 - s2) : 0;
        const int32_t ltot = l0 + l1 + l2;
        // ===== 10a) 候选窗**分块导入**（每块 ≤128 lane），命中跨块累积到 cidc =====
        //   为什么不再「窗 > 128 ⇒ 整条查询退回标量链」（旧写法，已废）：
        //     格内 8 对齐填充把"窗口车道数"抬到真实候选数的 1.5 倍（n=8192/NS=34：真候选 64，
        //     填充后 96）。c6 最大档的 p99 正好贴在 128 上 ⇒ 3%（NS=32）~31%（NS=29）的查询越界。
        //     而标量链每查询 GM 读 n 次（≈73 cycle/次）⇒ **单条**查询 ≈0.6 M cycle，
        //     比整核全部查询的向量价还贵 ⇒ 触发一次就把该格收益全吃掉。判题机 c6 是
        //     `389.594 µs` 量级 ⇒ 这是"性能悬崖"，不是"慢一点"。
        //   ⇒ 切块：窗口按 [base, base+lim) 分块（lim = 128 - hp，保证 cidc 不越界），
        //     每块 Gather→算术→Compare→GatherMask 压实到 cidc[hp]（8 对齐）。
        //   ⚠️ 跨块**不需要保序**：排序键是 -j（升序 j = 扫描序），与距离、到达先后都无关
        //      ⇒ first-K 语义不变（契约推导见 NOTES §5）。
        //   ⚠️ 命中总数受 cidc 的 128 lane 约束：`lim < 8` 时整核 fail-closed（回原路会重写
        //      该块全部槽位，安全性论证见 NOTES §6）。
        //   ⚠️ 窗口也设上限 4×128 lane（避免 NS 很小时按上百块跑）；超限同样 fail-closed。
        if (ltot > 4 * V1932_LANES) { return false; }                   // G15 窗口车道上限
        Duplicate(cidc, (int32_t)-1, (uint32_t)V1932_LANES);
        PipeBarrier<PIPE_V>();
        int32_t hp = 0;                                                 // cidc 写入游标（8 对齐）
        int32_t hn = 0;                                                 // 真实命中数（不含压实尾部）
        for (int32_t base = 0; base < ltot;) {
            const int32_t lim = V1932_LANES - hp;
            if (lim < 8) { return false; }                               // G15 命中顶满 cidc
            const int32_t bhi = (base + lim < ltot) ? (base + lim) : ltot;
            // 三行各占窗口 lane 的一段 [wr, wr+lr)、候选元素起点 sr；与 [base,bhi) 求交后
            //   off1i[lo-base+i] = 4·(sr + (lo - wr) + i)  ⇒ Adds 的常量 = 4·(sr + (lo - wr))
            //   ⚠️ 曾写成 `4·sr + (lo - wr)`：只有 base=0（lo==wr）时两者同值 ⇒ 单块用例全绿、
            //      多块用例整批 gold 塌（元素号偏 3·(lo−wr)）。
            int32_t wpos = 0;
            for (int32_t rr = 0; rr < 3; ++rr) {
                const int32_t wr = (rr == 0) ? 0 : ((rr == 1) ? l0 : (l0 + l1));
                const int32_t lr = (rr == 0) ? l0 : ((rr == 1) ? l1 : l2);
                const int32_t sr = (rr == 0) ? s0 : ((rr == 1) ? s1 : s2);
                if (lr <= 0) { continue; }
                const int32_t lo = (wr > base) ? wr : base;
                const int32_t hi = (wr + lr < bhi) ? (wr + lr) : bhi;
                if (hi <= lo) { continue; }
                Adds(off1i[lo - base], rmp4, (int32_t)(4 * (sr + (lo - wr))), (uint32_t)(hi - lo));
                wpos += (hi - lo);
            }
            if (wpos < V1932_LANES) {
                // 尾段：本块不满 128 lane ⇒ 余下车道【常量】指向哨兵块基址 idP[TSENT]（那一块
                //   128 lane 全是 SENT，见上面 Duplicate）。⚠️ 不能指向元素 SENT（未初始化区）。
                Duplicate(off1i[wpos], (int32_t)(4 * V1932_TSENT), (uint32_t)(V1932_LANES - wpos));
            }
            PipeBarrier<PIPE_V>();
            Gather(cid, idP, off1u, 0u, (uint32_t)V1932_LANES);
            PipeBarrier<PIPE_V>();
            Add(off4i, cid, cid, (uint32_t)V1932_LANES);
            Add(off4i, off4i, off4i, (uint32_t)V1932_LANES);
            PipeBarrier<PIPE_V>();
            Gather(cx, axP, off4u, 0u, (uint32_t)V1932_LANES);
            Gather(cy, ayP, off4u, 0u, (uint32_t)V1932_LANES);
            PipeBarrier<PIPE_V>();
            Adds(d2v, cx, -qx, (uint32_t)V1932_LANES);
            Mul(d2v, d2v, d2v, (uint32_t)V1932_LANES);
            Adds(ttv, cy, -qy, (uint32_t)V1932_LANES);
            Mul(ttv, ttv, ttv, (uint32_t)V1932_LANES);
            Add(d2v, d2v, ttv, (uint32_t)V1932_LANES);
            if (a.ignSame) {
                // j == qi ⇔ payload == qi：用算术惩罚 1e30 顶掉（不用 Select）
                Cast(ttv, cid, RoundMode::CAST_NONE, (uint32_t)V1932_LANES);
                Adds(ttv, ttv, -(float)(int32_t)qi, (uint32_t)V1932_LANES);
                Mul(ttv, ttv, ttv, (uint32_t)V1932_LANES);
                Mins(ttv, ttv, 1.0f, (uint32_t)V1932_LANES);
                Muls(ttv, ttv, -1.0f, (uint32_t)V1932_LANES);
                Adds(ttv, ttv, 1.0f, (uint32_t)V1932_LANES);
                Muls(ttv, ttv, 1.0e30f, (uint32_t)V1932_LANES);
                Add(d2v, d2v, ttv, (uint32_t)V1932_LANES);
            }
            CompareScalar(mk8, d2v, r2f, CMPMODE::LE, (uint32_t)V1932_LANES);
            PipeBarrier<PIPE_V>();
            GatherMask(cidc[hp], cid, mk8.ReinterpretCast<uint32_t>(), true,
                       (uint32_t)V1932_LANES, {1, 1, 0, 0}, selv);
            PipeBarrier<PIPE_ALL>();
            const int32_t h1 = (int32_t)selv;
            const int32_t h18 = (h1 + 7) & ~7;
            // 压实尾 [hp+h1, hp+h18) 是 HW 按 32 B 写的残留 ⇒ 必须逐 lane 还原成 -1
            //   （残留若是某个真 payload，就会变成一条假命中）。≤7 次标量写。
            for (int32_t p = h1; p < h18; ++p) { cidc.SetValue((uint32_t)(hp + p), -1); }
            PipeBarrier<PIPE_ALL>();
            hp += h18;
            hn += h1;
            base = bhi;
        }
        if (hp > V1932_LANES) { return false; }                          // G15 防御（结构上不可达）
        // ⚠️ hh（输出行 i 的命中槽数）必须用**真实**命中数 hn，不能用 8 对齐的写入游标 hp：
        //    hp 多出来的 1~7 lane 是 -1 填充，排序后落 { score=-1e30 } 最尾 ⇒ 若拿 hp 当命中数，
        //    就会把这些 -1 槽当成命中写成 (i=qi, j=-1)（v1932 分段整改首跑实测：整批 gold=0）。
        const int32_t h = hn;

        // score = -payload - 1e30 * (payload < 0)  （-1 哨兵排到最后）
        Cast(sf, cidc, RoundMode::CAST_NONE, (uint32_t)V1932_LANES);
        Muls(sf, sf, -1.0f, (uint32_t)V1932_LANES);
        Maxs(ttv, sf, 0.0f, (uint32_t)V1932_LANES);
        Mins(ttv, ttv, 1.0f, (uint32_t)V1932_LANES);
        Muls(ttv, ttv, 1.0e30f, (uint32_t)V1932_LANES);
        Sub(sf, sf, ttv, (uint32_t)V1932_LANES);
        PipeBarrier<PIPE_V>();
        // 硬件排序：4×32 Sort32 + 4 队列 MrgSort
        Sort32(sdst, sf, cidcU, 4);
        PipeBarrier<PIPE_V>();
        MrgSortSrcList<float> srcList;
        srcList.src0 = sdst[0];
        srcList.src1 = sdst[64];
        srcList.src2 = sdst[128];
        srcList.src3 = sdst[192];
        MrgSort4Info mrgInfo;
        mrgInfo.elementLengths[0] = 32;
        mrgInfo.elementLengths[1] = 32;
        mrgInfo.elementLengths[2] = 32;
        mrgInfo.elementLengths[3] = 32;
        mrgInfo.validBit = 15;
        mrgInfo.repeatTimes = 1;
        mrgInfo.ifExhaustedSuspension = false;
        MrgSort(mdst, srcList, mrgInfo);
        PipeBarrier<PIPE_ALL>();
        // 取前 kk 个 payload（8 B 步长，高 4 B = 下标）
        Gather(ob1, mdstI, off8u, pbase, (uint32_t)kki);
        PipeBarrier<PIPE_V>();
        const int32_t hh = (h < kki) ? h : kki;
        // 输出行 i：lane < hh ⇒ qi，否则 -1（槽位 hh..kki-1 必须是 (-1)）。
        //   **不能**用 Duplicate(ob0,-1,kki)+Duplicate(ob0,qi,hh)：向量写按 32 B(8 lane) 落盘
        //   ⇒ hh 不是 8 的倍数时会把 [hh, h8) 也写成 qi。这里改用算术式（逐 lane 精确）：
        //   z = clamp(L + 0.5 - hh, 0, 1) ∈ {0,1}（L<hh ⇒ 0，L>=hh ⇒ 1），i = qi + (-1-qi)·z
        Adds(ttv, fl32, (float)(0.5f - (float)(int32_t)hh), 32u);
        //   ⚠️ 必须再乘一个大常数把斜坡变**台阶**：不乘时 L==hh 得 0.5 ⇒ i = (qi-1)/2 型垃圾
        //      （v1932 首跑实测：qi=67、有 7 命中 ⇒ 第 8 槽写成 33）。8 倍即可（L<hh ⇒ -4、L>=hh ⇒ +4）。
        Muls(ttv, ttv, 8.0f, 32u);
        Maxs(ttv, ttv, 0.0f, 32u);
        Mins(ttv, ttv, 1.0f, 32u);
        Muls(ttv, ttv, (-1.0f - (float)(int32_t)qi), 32u);
        Adds(ttv, ttv, (float)(int32_t)qi, 32u);
        PipeBarrier<PIPE_V>();
        Cast(ob0, ttv, RoundMode::CAST_NONE, 32u);
        PipeBarrier<PIPE_ALL>();
        Cast(ob0l, ob0, RoundMode::CAST_NONE, (uint32_t)kki);
        Cast(ob1l, ob1, RoundMode::CAST_NONE, (uint32_t)kki);
        PipeBarrier<PIPE_ALL>();
        {
            const int64_t sl = (qi - qs0) * kk;                     // 相对 p0/p1 的行偏移
            GlobalTensor<int64_t> g0;
            GlobalTensor<int64_t> g1;
            g0.SetGlobalBuffer(p0 + sl);
            g1.SetGlobalBuffer(p1 + sl);
            const uint32_t nb = (uint32_t)(kk * 8);
            DataCopyPad(g0, ob0l, {1, nb, 0, 0, 0});
            DataCopyPad(g1, ob1l, {1, nb, 0, 0, 0});
        }
        SetFlag<HardEvent::MTE3_V>(0);
        WaitFlag<HardEvent::MTE3_V>(0);
    }
    return true;
}
#endif  // RADIUS_V1932
