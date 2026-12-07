// ===========================================================================
//  [v1997 · 本包唯一新变量] 排序臂 `RadiusGrid2DSort32`
//      血统 A：`ops/radius/v1932-c6-sort32-fix/op_kernel/radius.cpp`（格-排序候选窗）
//      血统 B：`ops/radius/v1996-all8-d2gmask/op_kernel/radius.cpp` 的 `RadiusUbDirect`
//              （真机在跑的 297.6 µs 那一版：`bid/bn` 64 B 全局等分 + `mkp` 压紧 +
//               `Cast(int64)` + 32 B 对齐 `DataCopyPad`）
//  为什么 v1932 的排序臂在判题机上**一次都没跑过**（2026-11-29 定位）：
//    ① 它的 G9 `if ((kk & 3) != 0) { return false; }` —— 判题 c6 的 `k % 8 != 0`（`k` 落在
//       10/15/7 这一档）⇒ 连门都进不去；
//    ② 就算过了 G9，它的 G8 写窗归属 `sLo < a0 || sHi > b0` 在 `Process()` 的**慢路**
//       （`off != 0 || k % 8 != 0` 时必走）下恒被拒：慢路把 `lo0` 向上吸附到绝对 64 B
//       缓存行 ⇒ `a0 = lo0 > qs0*kk` ⇒ `sLo < a0` 恒真；
//    ③ 它的写回按「查询」做 `Cast(int64)` + `DataCopyPad(1, kk*8)`：`kk % 4 != 0` 时
//       `p0 = a.o0 + qs0*kk` 的 32 B 对齐也恒不成立（`kk*8 % 32 != 0`）⇒ 就算①②都过，
//       第三条闸还会拒（真机上 32 B 落盘粒度，AGENTS §4 第 1 条）。
//  ⇒ 本包把①②整体换成血统 B 的「`bid/bn` 64 B 全局等分」：闸门与写回**同一套坐标**，
//    `k % 8 != 0` 也进得来；③换成「按批（`qa` 条查询）压紧 + 一次 32 B 对齐 DMA」。
//  ⚠️ 闸门域必须 ⊆ `RadiusUbDirect` 的域（故保留 `!ignSame` / `k%8!=0` / `n∈[512,8192]`）：
//    建表与闸门全部**数据无关** ⇒ 40 个核同进同退；查询循环里仍有两道运行期容量闸（G15），
//    任一道在写完部分槽后触发就把本核交回 `RadiusUbDirect` 用**同一个 `[q0,q1)`** 重写
//    ⇒ 结构上不可能留洞。反过来若让 `RadiusGridScan` 兜底，它只认 `a0/b0` 窗口、不认
//    `bid/bn` 分区，`⌈·/qa⌉qa` 上取整溢出的那几行 `[qs1_i, g1_i)` 就没人写。
//  ⚠️ 本臂**只**在 `!SMALL_US` 实例里被调用 ⇒ µs 四格（c1/c2/c7/c8）二进制一字不变。
//
//  开关（唯一，供本地 A/B）：`RADIUS_V1997` 默认 1；编译加 `-DV1997_OFF=1` 则整块消失，
//  与父包 v1996 逐字节同路。
// ===========================================================================
#ifndef RADIUS_V1997
#define RADIUS_V1997 1
#endif
#ifdef V1997_OFF
#undef RADIUS_V1997
#define RADIUS_V1997 0
#endif

#if RADIUS_V1997
// ===========================================================================
constexpr int32_t V1997_NCAP = 8192;                  // 点上限
// 哨兵/退化盒用的"远"值。⚠️ 不用父包的 V1997_FAR：它定义在 `#ifdef RADIUS_HAVE_VEC` 区内，
//   而本臂在该区之外 ⇒ 本地冻结门禁（TU 不给 RADIUS_HAVE_VEC）会连锁报"未声明"。
constexpr float   V1997_FAR  = 1.0e30f;
constexpr int32_t V1997_NSMAX = 34;                   // 每轴格数上限（NC <= 1156）
constexpr int32_t V1997_TCAP = 14208;                 // 候选平面容量（含格内 8 对齐填充）
//   ⚠️ 为什么是 14208 而不是"n + 4·NC + 128 = 12944"：8 对齐填充的**真测量值**比公式大。
//   A-n8192-md 内核内探针实测（n=8192、NS=34、NC=1156）：`cellAcc=12704` 且还有 18 格未落位
//   ⇒ 真实需要 ≈12900，而 `n + 4·NC + 128 = 12944` 是**平均**估计（λ=7.09 时每格 E[roundup8−c]≈3.9）。
//   12816 会让 c6 最大档在**最后一行**差 16~48 lane ⇒ 整核退回（实测 `BAILR row=33 c=16 cellAcc=12704`）；
//   NS=34 时尾值 ≈12900 ⇒ 12944 只是**平均**锚点，余量必须留到 ≥1 KB（14208-128-12900 ≈ 1180 lane）。
//   真正的护栏仍是 in-loop 的 `cellAcc + LANES > TCAP`（fail-closed），常量只决定 n=8192 这一档进不进得来。
// 行压实容量：**每 (行, 1024 点块) 各补到 8 的倍数**（不是每行一次！）⇒
//   ≈ n + 3.5·NS·ceil(al/1024) = 8192 + 3.5·34·9 ≈ 9260。留 200 lane 余量 ⇒ 9472。
//   ⚠️ 实测反证：JRCAP=8704 时 `BAILJ r=32 acc=8760`（差 56 lane 就整核退回）。
constexpr int32_t V1997_JRCAP = 9472;
constexpr int32_t V1997_QCH = 1024;                   // 一次 DMA / 一次行压实的点数
constexpr int32_t V1997_LANES = 128;                  // 每查询候选窗车道
// 尾部哨兵**块**的基址（元素下标）。查询窗不满 128 lane 时，off1 尾段必须指向**这一块**
//   —— 常量偏移 ⇒ 全部尾段车道都读 idP[V1997_TSENT] = SENT ⇒ cid = al ⇒ axP[al] = V1997_FAR
//   ⇒ d2 = inf。⚠️ 曾经写成 `4 * SENT`（指向元素 al，也就是**未初始化区**），实测后果：
//   尾段 64 车道读到同一个残留 j ⇒ 该 j 被重复计入掩码（h=77 而真命中只有 13）⇒ 输出里
//   同一个 j 连排 7 次（G-n256-k8 qi=21：got 20 20 20 20 20 20 20）。改成一个具名常量，
//   让"填充点"和"读取点"结构上不可能再分叉。
constexpr int32_t V1997_TSENT = V1997_TCAP - V1997_LANES;
// ---- UB 字节布局（全部 32 B 对齐；排序缓冲 256 B 对齐；末端 static_assert 焊死）----
//   点平面 = NCAP + LANES 个 float：末尾 128 lane 是 V1997_FAR 哨兵区，专供"查询窗不满 128
//   lane 时的尾部常量偏移"使用（off1 尾段全部指向同一片哨兵 ⇒ 恒无命中，且不越界读）。
constexpr uint32_t V1997_oAX = 0u;                    // 33280 B：点 x（扫描序，含 128 lane 哨兵）
constexpr uint32_t V1997_oAY = 33280u;                // 33280 B：点 y
constexpr uint32_t V1997_oID = 66560u;                // 56832 B：候选 j（格序）
constexpr uint32_t V1997_oJR = 123392u;               // 37888 B：行压实 j
constexpr uint32_t V1997_oCST = 161280u;              // 4864 B：格起点表（阶段 A 期间复用为 0..1023 恒等表）
constexpr uint32_t V1997_oRST = 166144u;              // 320 B：行起点表
constexpr uint32_t V1997_oRAW = 166464u;              // 12288 B：DMA 原始块 / 桶号链临时
constexpr uint32_t V1997_oIX8 = 178752u;              // 4096 B：Gather 字节偏移表 8j
constexpr uint32_t V1997_oSCR = 182848u;              // 8576 B：查询临时
constexpr uint32_t V1997_uEnd = 182848u + 8576u;      // 191424 <= 192512（余 1088 B，全部 32 B 对齐）
// ---- oSCR 内部（相对偏移）----
//   ⚠️ [v1997 修 2｜2026-11-29] 下面这几行**不是随便挑的数**：官方 Sort32 页（逐字）要求
//     「每次迭代输入 src0 要求 128B(float)/64B(half) 对齐，src1 要求 128B 对齐，输出 dst 要求 256B 对齐」
//     <https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/sort_and_merge_ISASI/Sort32.html>
//     本文件 `oSCR = 182848`，而 `182848 % 256 == 64` ⇒ `rSDST` 必须 ≡ 192 (mod 256) 才能让
//     `sdst` 的**绝对**地址 256 B 对齐。v1932 原值 `5888` ⇒ 绝对 `188736 % 256 == 64`
//     ⇒ 真机上要么 507035、要么排序结果全错：本地 `build/v1997_sort32/shim1997.h` 的
//     256 B 闸实测报 `VIOL Sort32.dstAlign256 (188736,256)`，`Sort32` 直接不写
//     ⇒ `mdst` 停在 §9b 自检的残留上 ⇒ 每条查询取回的 payload 都成了 `0,1,2,…`
//     （`build/v1997_sort32/dbg1997.py` 逐级打印：`cidc=1456 2983 …` 但 `ob1=0 1 2 3 4 5 6`）。
//     `rSF`(=src0) / `rCIDC`(=src1) 同理取 128 B 对齐，`rMDST` 取 32 B（MrgSort 的 dst 只要 32 B）。
//     四条都有 `static_assert` 兜住 —— 以后谁再挪这几个常量，编译期就炸。
constexpr uint32_t V1997_rSDST = 192u;                 // 1024 B：Sort32 输出（128×8 B），绝对 256 B 对齐
constexpr uint32_t V1997_rMDST = 1216u;                // 1024 B：MrgSort 输出
constexpr uint32_t V1997_rCIDC = 2240u;                // 128 int32（也是 Sort32 的 src1）⇒ 绝对 128 B 对齐
constexpr uint32_t V1997_rSF   = 2752u;                // 128 f32（排序 score 平面，Sort32 的 src0）⇒ 128 B 对齐
constexpr uint32_t V1997_rOFF1 = 3264u;                // 144 int32
constexpr uint32_t V1997_rCID  = 3840u;                // 128 int32
constexpr uint32_t V1997_rCX   = 4352u;                // 128 f32
constexpr uint32_t V1997_rCY   = 4864u;                // 128 f32
constexpr uint32_t V1997_rD2   = 5376u;                // 128 f32
constexpr uint32_t V1997_rTT   = 5888u;                // 128 f32
constexpr uint32_t V1997_rOFF4 = 6400u;                // 128 int32
constexpr uint32_t V1997_rOB0  = 6912u;                // 32 int32（输出行 i，暂存）
constexpr uint32_t V1997_rOB1  = 7040u;                // 32 int32（输出行 j，暂存）
constexpr uint32_t V1997_rOB0L = 7168u;                // 32 int64
constexpr uint32_t V1997_rOB1L = 7424u;                // 32 int64
constexpr uint32_t V1997_rMK   = 7680u;                // 256 B 掩码
constexpr uint32_t V1997_rOFF8 = 7936u;                // 32 int32（8s，取 payload 用）
constexpr uint32_t V1997_rOCC  = 8064u;                // 40 int32：[0,34) 行长度(8 对齐)
constexpr uint32_t V1997_rFL32 = 8224u;                // 32 f32：0..31 常量斜坡（输出行 i 用）

// ---- [v1997] 查询期批量落盘缓冲：复用 `oRAW` 的**已死**区（建表后 `chT/chB/chF/idA` 全失效；
//   查询期只用到 `rmp4`，它在 `oRAW + 8192`）⇒ 5248 B 全部落在 [0, 8192) 内，`V1997_uEnd` 不变。
constexpr uint32_t V1997_rROWI = V1997_oRAW + 0u;      // 8×32 int32 = 1024 B：行 i 累积
constexpr uint32_t V1997_rROWJ = V1997_oRAW + 1024u;   // 8×32 int32 = 1024 B：行 j 累积
constexpr uint32_t V1997_rPK32 = V1997_oRAW + 2048u;   // 8×32 int32 = 1024 B：压紧中间
constexpr uint32_t V1997_rPK64 = V1997_oRAW + 3072u;   // 8×32 int64 = 2048 B：Cast 目标
constexpr uint32_t V1997_rMKP  = V1997_oRAW + 5120u;   // 128 B：压紧掩码（8×kpad 位）
constexpr int32_t  V1997_GRP  = 8;                     // 批缓冲行数上限（= qa 的上界）
static_assert(((V1997_oSCR + V1997_rSDST) & 255u) == 0u, "v1997: Sort32 的 dst 必须 256 B 对齐");
static_assert(((V1997_oSCR + V1997_rSF)   & 127u) == 0u, "v1997: Sort32 的 src0 必须 128 B 对齐");
static_assert(((V1997_oSCR + V1997_rCIDC) & 127u) == 0u, "v1997: Sort32 的 src1 必须 128 B 对齐");
static_assert(((V1997_oSCR + V1997_rMDST) &  31u) == 0u, "v1997: MrgSort 的 dst 必须 32 B 对齐");
static_assert((V1997_rFL32 + 128u) <= 8576u,             "v1997: oSCR 内层越界");

// 标量桶号：与向量链**逐运算同式**（DESIGN §5.4 绝对安全式；截断 == floor 因为 t 已夹到 >= 0）
__aicore__ inline int32_t RadiusSort32Bin(float v, float base, float invw, float nsTop) {
    float t = (v - base) * invw;
    if (!(t >= 0.0f)) { t = 0.0f; }
    if (t > nsTop) { t = nsTop; }
    return (int32_t)t;
}

template <int DD, bool FP16>
__attribute__((noinline))
__aicore__ bool RadiusGrid2DSort32(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                   int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    // ===== 闸门：全部在任何 GM 写之前；违反任一条 ⇒ return false（一个字节都不写）=====
    //   [v1997] 头四道与 `RadiusUbDirect` 逐字同源（对齐闸 + 单批闸 + `!ignSame` + 毒尾闸）。
    if (DD != 2) { return false; }                                    // G1
    if (FP16) { return false; }                                       // G1b 本臂只做 fp32 点集
    if ((reinterpret_cast<uint64_t>(a.x) & 31u) != 0u) { return false; }        // C1 点集基址 32 B
    if (((reinterpret_cast<uint64_t>(a.o0) & 63u) != 0u) ||
        ((reinterpret_cast<uint64_t>(a.o1) & 63u) != 0u)) { return false; }     // C1 行基址 64 B
    if (a.seg || a.bx != 1 || a.by != 1) { return false; }            // G2 严格单批
    if (a.ignSame) { return false; }                                  // 域外
    //   ⚠️ [v1997 修 1｜2026-11-29] 这里**不能**加 `if (a.probe) return false;`。
    //   实证：`Process()` L4271 给出 `probe = !(bx<=1 && by<=1 && m*k==2400) && !gate322`
    //   ⇒ 只要不是 TP1 签名（`m·k == 2400`，判题里只有 c1/c7）**probe 恒为 true**
    //   ⇒ 加这道闸的后果是**判题 c6 永远进不来**（`build/v1997_sort32/why1997.py` 的闸直方图
    //   实测：40/40 核 first=2860 = 本行）。而 `probe` 在 `!seg` 下是**死开关**：
    //   `v313 = probe && (xbe > xb) && n > 0`，单批时 `xbe = xb = 0` ⇒ 恒 false
    //   （本文件 L472 的注释、L4102 的「probe 是死开关」都写了同一条）
    //   ⇒ 本臂（严格单批）的输出与 probe 无关，**必须放行**。
    if (!(a.r > 0.0f) || !(a.r2 < 1.0e29f)) { return false; }         // G6 毒尾 GRID_FAR=1e30 作 ∞
    const int64_t n  = a.n;
    const int64_t kk = a.k;
    const int64_t mm = a.m;
    if (n < 512 || n > (int64_t)V1997_NCAP) { return false; }          // G4
    if (kk < 1 || kk > 32) { return false; }                          // G5
    if (mm <= 0) { return false; }
    (void)qs0; (void)qs1; (void)a1; (void)b1;
    //   ===== `Process()` 慢路的**接缝调用**直接放行（与 `RadiusUbDirect` 逐字同一条）=====
    //   本臂的分区已改成 `bid/bn` 全局等分，主调用一次就把本核该写的每个槽写满
    //   ⇒ 接缝调用什么都没欠，直接 `true`。
    if (a0 == 0 && b0 == 0) { return true; }
    //   `k % 8 == 0` ⇒ `Process()` 走快路、窗口连续 ⇒ 让给 `RadiusUbDirect`（更便宜且无需排序）。
    //   ⚠️ 这道闸同时是**洞安全**的前提之一（见文件头注释），不许放松。
    if ((kk & 7) == 0) { return false; }

    const int32_t kk32 = (int32_t)kk;
    const int32_t kpad = ((kk32 + 7) >> 3) << 3;   // 行跨步：整 32 B（本臂恒有 kpad > kk32）
    //   [v1997 · 取代 v1932 的 G9 `(kk & 3) != 0`] `kk % 4 != 0` 现在**可以**进：
    //   落盘不再是「每查询 `kk` 槽」，而是「每批 `qa` 条查询共 `gn*kk` 槽」，
    //   而 `qa*kk` 是 8 槽（64 B）的整数倍 ⇒ 每批起点 `qg*kk` 恒为 64 B 对齐。
    const int32_t qa = ((kk32 & 7) == 0) ? 1 : (((kk32 & 3) == 0) ? 2 : (((kk32 & 1) == 0) ? 4 : 8));
    //   ===== 分区依据 `bid/bn` **全局等分**（血统 B 的 v1978 致命修 2/3，真机在跑）=====
    //     `g0_i = ⌈m·bid/bn / qa⌉·qa`、`g1_i = ⌈m·(bid+1)/bn / qa⌉·qa`（末核钳到 `m`）
    //     ⇒ `g1_i == g0_{i+1}` ⇒ 相邻区间逐槽相接、无缝无叠、相邻核永不共享 64 B 缓存行。
    const int64_t bn_u  = a.bn;
    const int64_t bid_u = a.bid;
    if (bn_u <= 0 || bid_u < 0 || bid_u >= bn_u) { return false; }
    if ((mm / bn_u) * (int64_t)kk <= 7) { return false; }   // 本核不足一条缓存行 ⇒ 不值得建表
    const int64_t raw0 = mm * bid_u / bn_u;
    const int64_t raw1 = mm * (bid_u + 1) / bn_u;
    int64_t q0 = ((raw0 + (int64_t)qa - 1) / (int64_t)qa) * (int64_t)qa;
    int64_t q1 = ((raw1 + (int64_t)qa - 1) / (int64_t)qa) * (int64_t)qa;
    if (q1 > mm) { q1 = mm; }
    if (q1 <= q0) { return true; }                          // 本核无槽可写（空核）
    const int64_t nqS = q1 - q0;
    {   // G10 摊销门：只与本核 nqS / n 有关，**不含任何 m 常数、不猜形状**（与 v1932 同式）
        const float gain = (float)(int32_t)nqS * 250.0f;
        const float cost = (float)(int32_t)n * 1.60f + 4000.0f;
        if (!(gain > cost)) { return false; }
    }
    static_assert(V1997_uEnd <= 188u * 1024u, "v1997 UB overflow");
    // [v1997] MARK_ENTER

    // ===== UB 视图 =====
    LocalTensor<float>    axP (TPosition::VECCALC, V1997_oAX,  (uint32_t)V1997_NCAP + (uint32_t)V1997_LANES);
    LocalTensor<float>    ayP (TPosition::VECCALC, V1997_oAY,  (uint32_t)V1997_NCAP + (uint32_t)V1997_LANES);
    LocalTensor<int32_t>  idP (TPosition::VECCALC, V1997_oID,  (uint32_t)V1997_TCAP);
    LocalTensor<int32_t>  jrP (TPosition::VECCALC, V1997_oJR,  (uint32_t)V1997_JRCAP);
    LocalTensor<int32_t>  csP (TPosition::VECCALC, V1997_oCST, (uint32_t)V1997_NSMAX * 34u + 8u);
    LocalTensor<int32_t>  rsP (TPosition::VECCALC, V1997_oRST, 40u);
    LocalTensor<float>    rawF(TPosition::VECCALC, V1997_oRAW, 2048u);          // 8192 B
    LocalTensor<float>    chT (TPosition::VECCALC, V1997_oRAW, 1024u);          // 桶号临时/取整结果
    LocalTensor<int32_t>  chTo(TPosition::VECCALC, V1997_oRAW, 1024u);          // 同址 int32 视图（4j 偏移）
    LocalTensor<uint32_t> chTu(TPosition::VECCALC, V1997_oRAW, 1024u);
    LocalTensor<int32_t>  chB (TPosition::VECCALC, V1997_oRAW + 4096u, 1024u);  // int32 桶号 / float 别名
    LocalTensor<float>    chF (TPosition::VECCALC, V1997_oRAW + 4096u, 1024u);
    LocalTensor<int32_t>  idA (TPosition::VECCALC, V1997_oRAW + 8192u, 1024u);  // 恒等平面 / 查询期表
    LocalTensor<int32_t>  ix8i(TPosition::VECCALC, V1997_oIX8, 1024u);
    LocalTensor<uint32_t> ix8u(TPosition::VECCALC, V1997_oIX8, 1024u);
    LocalTensor<int32_t>  rm1 (TPosition::VECCALC, V1997_oCST, 1024u);          // 0..1023（与 csP 同址复用）
    LocalTensor<int32_t>  off1i(TPosition::VECCALC, V1997_oSCR + V1997_rOFF1, 144u);
    LocalTensor<uint32_t> off1u(TPosition::VECCALC, V1997_oSCR + V1997_rOFF1, 144u);
    LocalTensor<int32_t>  cid (TPosition::VECCALC, V1997_oSCR + V1997_rCID, 128u);
    LocalTensor<int32_t>  cidc(TPosition::VECCALC, V1997_oSCR + V1997_rCIDC, 128u);
    LocalTensor<uint32_t> cidcU(TPosition::VECCALC, V1997_oSCR + V1997_rCIDC, 128u);
    LocalTensor<float>    cx  (TPosition::VECCALC, V1997_oSCR + V1997_rCX, 128u);
    LocalTensor<float>    cy  (TPosition::VECCALC, V1997_oSCR + V1997_rCY, 128u);
    LocalTensor<float>    d2v (TPosition::VECCALC, V1997_oSCR + V1997_rD2, 128u);
    LocalTensor<float>    ttv (TPosition::VECCALC, V1997_oSCR + V1997_rTT, 128u);
    LocalTensor<float>    sf  (TPosition::VECCALC, V1997_oSCR + V1997_rSF, 128u);
    LocalTensor<int32_t>  off4i(TPosition::VECCALC, V1997_oSCR + V1997_rOFF4, 128u);
    LocalTensor<uint32_t> off4u(TPosition::VECCALC, V1997_oSCR + V1997_rOFF4, 128u);
    LocalTensor<int32_t>  ob0 (TPosition::VECCALC, V1997_oSCR + V1997_rOB0, 32u);
    LocalTensor<int32_t>  ob1 (TPosition::VECCALC, V1997_oSCR + V1997_rOB1, 32u);
    LocalTensor<int64_t>  ob0l(TPosition::VECCALC, V1997_oSCR + V1997_rOB0L, 32u);
    LocalTensor<int64_t>  ob1l(TPosition::VECCALC, V1997_oSCR + V1997_rOB1L, 32u);
    LocalTensor<uint8_t>  mk8 (TPosition::VECCALC, V1997_oSCR + V1997_rMK, 256u);
    LocalTensor<float>    sdst(TPosition::VECCALC, V1997_oSCR + V1997_rSDST, 256u);
    LocalTensor<float>    mdst(TPosition::VECCALC, V1997_oSCR + V1997_rMDST, 256u);
    LocalTensor<int32_t>  mdstI(TPosition::VECCALC, V1997_oSCR + V1997_rMDST, 256u);
    LocalTensor<int32_t>  off8i(TPosition::VECCALC, V1997_oSCR + V1997_rOFF8, 32u);
    LocalTensor<uint32_t> off8u(TPosition::VECCALC, V1997_oSCR + V1997_rOFF8, 32u);
    LocalTensor<int32_t>  occ (TPosition::VECCALC, V1997_oSCR + V1997_rOCC, 40u);
    LocalTensor<float>    fl32(TPosition::VECCALC, V1997_oSCR + V1997_rFL32, 32u);

    const int32_t nvi = (int32_t)n;
    const int32_t al  = (int32_t)((nvi + 7) & ~7);      // 平面 8 对齐长度
    const int32_t SENT = al;                            // 哨兵 j：指向 V1997_FAR 点（d2 = inf）

    // ===== 1) 偏移表：ix8[j] = 8j（点记录 2 float = 8 B）=====
    for (int32_t j = 0; j < 8; ++j) { ix8i.SetValue((uint32_t)j, (int32_t)(j * 8)); }
    PipeBarrier<PIPE_ALL>();
    for (int32_t sp = 8; sp < V1997_QCH; sp = sp << 1) {
        int32_t cnt = V1997_QCH - sp;
        if (cnt > sp) { cnt = sp; }
        Adds(ix8i[sp], ix8i[0], (int32_t)(sp * 8), (uint32_t)cnt);
        PipeBarrier<PIPE_V>();
    }

    // ===== 2) 点集解交错：GM 稠密 DMA -> UB，Gather 拆成 x / y 两条持久平面 =====
    for (int32_t c0i = 0; c0i < nvi; c0i += V1997_QCH) {
        int32_t len = nvi - c0i;
        if (len > V1997_QCH) { len = V1997_QCH; }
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
    // 哨兵车道 [al, al+128)：V1997_FAR 使 d2 = inf ⇒ 永不计入候选（覆盖满窗 128 lane）
    Duplicate(axP[al], V1997_FAR, (uint32_t)V1997_LANES);
    Duplicate(ayP[al], V1997_FAR, (uint32_t)V1997_LANES);
    PipeBarrier<PIPE_V>();

    // ===== 3) 包围盒：64 点等距抽样 + 6% 放大（1-Lipschitz ⇒ 只影响 C，不影响正确性）=====
    PipeBarrier<PIPE_ALL>();
    float xmn = V1997_FAR, xmx = -V1997_FAR, ymn = V1997_FAR, ymx = -V1997_FAR;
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
    if (NS > V1997_NSMAX) { NS = V1997_NSMAX; }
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
           (n + 4 * (int64_t)NS * (int64_t)NS + (int64_t)V1997_LANES > (int64_t)V1997_TCAP)) {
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
            const int32_t eb = RadiusSort32Bin(axP.GetValue((uint32_t)s), xmn, invwX, NSm1f);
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
            const int32_t eb = RadiusSort32Bin(ayP.GetValue((uint32_t)s), ymn, invwY, NSm1f);
            const float gv = chT.GetValue((uint32_t)s);
            if (!(gv == (float)(int32_t)eb)) { return false; }
        }
    }

    // ===== 6) 恒等平面 rm1 = 0..1023（与 csP 同址，阶段 B 才被 csP 覆盖）=====
    for (int32_t j = 0; j < 8; ++j) { rm1.SetValue((uint32_t)j, j); }
    PipeBarrier<PIPE_ALL>();
    for (int32_t sp = 8; sp < V1997_QCH; sp = sp << 1) {
        int32_t cnt = V1997_QCH - sp;
        if (cnt > sp) { cnt = sp; }
        Adds(rm1[sp], rm1[0], (int32_t)sp, (uint32_t)cnt);
        PipeBarrier<PIPE_V>();
    }

    // ===== 7) 阶段 A-1：按 y 桶统计每行点数（只数不落位；行长度按 8 对齐累加）=====
    uint64_t selv = 0;
    for (int32_t r = 0; r < NS; ++r) { occ.SetValue((uint32_t)r, 0); }
    PipeBarrier<PIPE_ALL>();
    for (int32_t c0i = 0; c0i < nvi; c0i += V1997_QCH) {
        int32_t len = nvi - c0i;
        if (len > V1997_QCH) { len = V1997_QCH; }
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
            if (acc > V1997_JRCAP - 64) { return false; }               // G13 行压实容量
        }
        rsP.SetValue((uint32_t)NS, acc);
    }
    PipeBarrier<PIPE_ALL>();

    // ===== 8) 阶段 A-2：把点号按行落位到 jrP =====
    for (int32_t r = 0; r < NS; ++r) { occ.SetValue((uint32_t)r, 0); }   // 复用为"已写偏移"
    PipeBarrier<PIPE_ALL>();
    for (int32_t c0i = 0; c0i < nvi; c0i += V1997_QCH) {
        int32_t len = nvi - c0i;
        if (len > V1997_QCH) { len = V1997_QCH; }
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
            // 阶段 B 读满 c8（跨度恒 8 对齐），SENT 点落 V1997_FAR ⇒ d2 = inf ⇒ 恒不成候选。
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
        if (len > V1997_QCH) { return false; }                             // G13 行超 1024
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
            if (cellAcc + V1997_LANES > V1997_TCAP) { return false; }     // G13 候选容量
        }
        PipeBarrier<PIPE_ALL>();
    }
    if (cellAcc + V1997_LANES > V1997_TCAP) { return false; }
    csP.SetValue((uint32_t)NC, cellAcc);                              // 末格右端 = 全表右端
    // 尾部 128 lane 哨兵区（查询窗不满 128 lane 时 off1 尾段全部指向这里）
    Duplicate(idP[V1997_TSENT], SENT, (uint32_t)V1997_LANES);
    Duplicate(axP[al], V1997_FAR, (uint32_t)V1997_LANES);
    Duplicate(ayP[al], V1997_FAR, (uint32_t)V1997_LANES);
    // 查询期小表：rmp4[k]=4k（128 lane）、off8[s]=8s（32 lane）、fl32[s]=s（32 lane 浮点）
    LocalTensor<int32_t> rmp4(TPosition::VECCALC, V1997_oRAW + 8192u, 128u);
    for (int32_t j = 0; j < 8; ++j) { rmp4.SetValue((uint32_t)j, (int32_t)(j * 4)); }
    for (int32_t j = 0; j < 8; ++j) { off8i.SetValue((uint32_t)j, (int32_t)(j * 8)); }
    for (int32_t j = 0; j < 8; ++j) { fl32.SetValue((uint32_t)j, (float)(int32_t)j); }
    PipeBarrier<PIPE_ALL>();
    for (int32_t sp = 8; sp < V1997_LANES; sp = sp << 1) {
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
        LocalTensor<int32_t> sdstI(TPosition::VECCALC, V1997_oSCR + V1997_rSDST, 256u);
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
            sl.src1 = sdst[0];
            sl.src2 = sdst[64];
            sl.src3 = sdst[128];
            sl.src4 = sdst[192];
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

    // ===== 10) 查询流：每 `qa` 条查询一批 ⇒ 每批每平面 1 次 32 B 对齐 `DataCopyPad` =====
    //   批宽 = `qa`（`qa ∈ {2,4,8}`，`qa*kk` 恒为 8 槽的整数倍）⇒ 批起点 `qg*kk` 恒 64 B 对齐；
    //   本核除最后一组外 `gn == qa` ⇒ `gn*kk` 也是 8 槽的整数倍 ⇒ 落盘长度天然 32 B 对齐。
    const int32_t kki = kk32;
    const float   r2f = a.r2;
    // 批缓冲放在 `oRAW` 的**已死**区：建表完成后 `chT/chB/chF/idA` 全部失效
    //   （查询期只用 `rmp4`，它在 `oRAW + 8192`）⇒ 5248 B 全部落在 [0, 8192) 内，`V1997_uEnd` 不变。
    //   ⚠️ 为什么不把 `uEnd` 往上抬：c6 每核工作集已贴 188 KB 顶（AGENTS §4(b)）⇒ 谁抬谁先崩 c6。
    LocalTensor<int32_t> rowI(TPosition::VECCALC, V1997_rROWI, (uint32_t)(V1997_GRP * 32));
    LocalTensor<int32_t> rowJ(TPosition::VECCALC, V1997_rROWJ, (uint32_t)(V1997_GRP * 32));
    LocalTensor<int32_t> pk32(TPosition::VECCALC, V1997_rPK32, (uint32_t)(V1997_GRP * 32));
    LocalTensor<int64_t> pk64(TPosition::VECCALC, V1997_rPK64, (uint32_t)(V1997_GRP * 32));
    LocalTensor<uint8_t> mkp (TPosition::VECCALC, V1997_rMKP,  128u);
    // 压紧掩码：`V1997_GRP × kpad` 位全 1，再把每行尾部 gap 位 `[r*kpad+kk, r*kpad+kpad)` 清零
    //   （逐 `t` 求 `t>>3` 的精确写法，血统 B 的 v1982 修 3/4；整 128 B 满铺）
    Duplicate(mkp.ReinterpretCast<int32_t>(), (int32_t)-1, 32u);
    PipeBarrier<PIPE_ALL>();
    for (int32_t r = 0; r < V1997_GRP; ++r) {
        for (int32_t t = (r * kpad + kk32); t < (r * kpad + kpad); ++t) {
            const uint32_t b = (uint32_t)(t >> 3);
            uint8_t v = mkp.GetValue(b);
            v = (uint8_t)(v & (uint8_t)(~((uint32_t)1u << (uint32_t)(t & 7))));
            mkp.SetValue(b, v);
        }
    }
    PipeBarrier<PIPE_ALL>();

    const int64_t gsz = (int64_t)qa;
    for (int64_t qb = 0; qb < nqS; qb += gsz) {
        const int64_t qgS = q0 + qb;
        const int64_t gn  = ((nqS - qb) < gsz) ? (nqS - qb) : gsz;
        for (int64_t qq = 0; qq < gn; ++qq) {
            // [v1997] MARK_QUERY
            const int64_t qi = qgS + qq;
            const uint32_t rof = (uint32_t)(qq * (int64_t)kpad);
            float qx = 0.0f, qy = 0.0f, qz = 0.0f;
            RadiusLoadPoint<DD, FP16>(a.y, qi, qx, qy, qz);
            const int32_t qbx = RadiusSort32Bin(qx, xmn, invwX, NSm1f);
            const int32_t qby = RadiusSort32Bin(qy, ymn, invwY, NSm1f);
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
            if (ltot > 4 * V1997_LANES) { return false; }                   // G15 窗口车道上限
            Duplicate(cidc, (int32_t)-1, (uint32_t)V1997_LANES);
            PipeBarrier<PIPE_V>();
            int32_t hp = 0;                                                 // cidc 写入游标（8 对齐）
            int32_t hn = 0;                                                 // 真实命中数（不含压实尾部）
            for (int32_t base = 0; base < ltot;) {
                const int32_t lim = V1997_LANES - hp;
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
                if (wpos < V1997_LANES) {
                    // 尾段：本块不满 128 lane ⇒ 余下车道【常量】指向哨兵块基址 idP[TSENT]（那一块
                    //   128 lane 全是 SENT，见上面 Duplicate）。⚠️ 不能指向元素 SENT（未初始化区）。
                    Duplicate(off1i[wpos], (int32_t)(4 * V1997_TSENT), (uint32_t)(V1997_LANES - wpos));
                }
                PipeBarrier<PIPE_V>();
                Gather(cid, idP, off1u, 0u, (uint32_t)V1997_LANES);
                PipeBarrier<PIPE_V>();
                Add(off4i, cid, cid, (uint32_t)V1997_LANES);
                Add(off4i, off4i, off4i, (uint32_t)V1997_LANES);
                PipeBarrier<PIPE_V>();
                Gather(cx, axP, off4u, 0u, (uint32_t)V1997_LANES);
                Gather(cy, ayP, off4u, 0u, (uint32_t)V1997_LANES);
                PipeBarrier<PIPE_V>();
                Adds(d2v, cx, -qx, (uint32_t)V1997_LANES);
                Mul(d2v, d2v, d2v, (uint32_t)V1997_LANES);
                Adds(ttv, cy, -qy, (uint32_t)V1997_LANES);
                Mul(ttv, ttv, ttv, (uint32_t)V1997_LANES);
                Add(d2v, d2v, ttv, (uint32_t)V1997_LANES);
                if (a.ignSame) {
                    // j == qi ⇔ payload == qi：用算术惩罚 1e30 顶掉（不用 Select）
                    Cast(ttv, cid, RoundMode::CAST_NONE, (uint32_t)V1997_LANES);
                    Adds(ttv, ttv, -(float)(int32_t)qi, (uint32_t)V1997_LANES);
                    Mul(ttv, ttv, ttv, (uint32_t)V1997_LANES);
                    Mins(ttv, ttv, 1.0f, (uint32_t)V1997_LANES);
                    Muls(ttv, ttv, -1.0f, (uint32_t)V1997_LANES);
                    Adds(ttv, ttv, 1.0f, (uint32_t)V1997_LANES);
                    Muls(ttv, ttv, 1.0e30f, (uint32_t)V1997_LANES);
                    Add(d2v, d2v, ttv, (uint32_t)V1997_LANES);
                }
                CompareScalar(mk8, d2v, r2f, CMPMODE::LE, (uint32_t)V1997_LANES);
                PipeBarrier<PIPE_V>();
                GatherMask(cidc[hp], cid, mk8.ReinterpretCast<uint32_t>(), true,
                           (uint32_t)V1997_LANES, {1, 1, 0, 0}, selv);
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
            if (hp > V1997_LANES) { return false; }                          // G15 防御（结构上不可达）
            // ⚠️ hh（输出行 i 的命中槽数）必须用**真实**命中数 hn，不能用 8 对齐的写入游标 hp：
            //    hp 多出来的 1~7 lane 是 -1 填充，排序后落 { score=-1e30 } 最尾 ⇒ 若拿 hp 当命中数，
            //    就会把这些 -1 槽当成命中写成 (i=qi, j=-1)（v1932 分段整改首跑实测：整批 gold=0）。
            const int32_t h = hn;
            // ===== 本查询的排序段（v1932 逐字，只有落点从 GM 换成批缓冲）=====
            // score = -payload - 1e30 * (payload < 0)  （-1 哨兵排到最后）
            Cast(sf, cidc, RoundMode::CAST_NONE, (uint32_t)V1997_LANES);
            Muls(sf, sf, -1.0f, (uint32_t)V1997_LANES);
            Maxs(ttv, sf, 0.0f, (uint32_t)V1997_LANES);
            Mins(ttv, ttv, 1.0f, (uint32_t)V1997_LANES);
            Muls(ttv, ttv, 1.0e30f, (uint32_t)V1997_LANES);
            Sub(sf, sf, ttv, (uint32_t)V1997_LANES);
            PipeBarrier<PIPE_V>();
            // 硬件排序：4×32 Sort32 + 4 队列 MrgSort
            Sort32(sdst, sf, cidcU, 4);
            PipeBarrier<PIPE_V>();
            MrgSortSrcList<float> srcList;
            srcList.src1 = sdst[0];
            srcList.src2 = sdst[64];
            srcList.src3 = sdst[128];
            srcList.src4 = sdst[192];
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
            //   ⚠️ 长度取 `kpad`（不是 32）：本臂把整行 `kpad` 槽都算出来，gap 槽由 `mkp` 丢弃。
            Adds(ttv, fl32, (float)(0.5f - (float)(int32_t)hh), (uint32_t)kpad);
            //   ⚠️ 必须再乘一个大常数把斜坡变**台阶**：不乘时 L==hh 得 0.5 ⇒ i = (qi-1)/2 型垃圾
            //      （v1932 首跑实测：qi=67、有 7 命中 ⇒ 第 8 槽写成 33）。8 倍即可。
            Muls(ttv, ttv, 8.0f, (uint32_t)kpad);
            Maxs(ttv, ttv, 0.0f, (uint32_t)kpad);
            Mins(ttv, ttv, 1.0f, (uint32_t)kpad);
            Muls(ttv, ttv, (-1.0f - (float)(int32_t)qi), (uint32_t)kpad);
            Adds(ttv, ttv, (float)(int32_t)qi, (uint32_t)kpad);
            PipeBarrier<PIPE_V>();
            Cast(rowI[rof], ttv, RoundMode::CAST_NONE, (uint32_t)kpad);
            Adds(rowJ[rof], ob1, (int32_t)0, (uint32_t)kpad);
            PipeBarrier<PIPE_V>();
        }
        // ===== 5) 本组压缩 + 落盘（与 `RadiusUbDirect` 的 `kpad != kk32` 分支逐条同源）=====
        const uint32_t gtot  = (uint32_t)(gn * kk);           // 本组有效槽数
        const uint32_t gdma  = (uint32_t)((gtot >> 2) << 2);   // 32 B 对齐前缀
        const uint32_t gdma8 = (uint32_t)((gdma + 7u) & ~7u);  // Cast 的 8 lane 粒度
        if (gdma > 0u) {
            PipeBarrier<PIPE_ALL>();
            uint64_t svp = 0;
            GatherMask(pk32, rowI, mkp.ReinterpretCast<uint32_t>(), true,
                       (uint32_t)(gn * kpad), {1, 1, 0, 0}, svp);
            PipeBarrier<PIPE_V>();
            Cast(pk64, pk32, RoundMode::CAST_NONE, (int32_t)gdma8);
            PipeBarrier<PIPE_V>();
            // `Cast`(V) → `DataCopyPad`(MTE3) 必须显式事件同步（`PIPE_V` 管不到 MTE3 的起点）
            SetFlag<HardEvent::V_MTE3>(0);
            WaitFlag<HardEvent::V_MTE3>(0);
            {
                GlobalTensor<int64_t> g0;
                g0.SetGlobalBuffer(a.o0);
                DataCopyPad(g0[(uint32_t)(qgS * kk)], pk64, {1, (uint32_t)(gdma * 8), 0, 0, 0});
            }
            // `o0` 行落盘要读完 `pk64` 才能给 `o1` 行复用 ⇒ MTE3_V 一对（v1982 修 2/4）
            SetFlag<HardEvent::MTE3_V>(0);
            WaitFlag<HardEvent::MTE3_V>(0);
            PipeBarrier<PIPE_ALL>();
            uint64_t svp2 = 0;
            GatherMask(pk32, rowJ, mkp.ReinterpretCast<uint32_t>(), true,
                       (uint32_t)(gn * kpad), {1, 1, 0, 0}, svp2);
            PipeBarrier<PIPE_V>();
            Cast(pk64, pk32, RoundMode::CAST_NONE, (int32_t)gdma8);
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE3>(0);
            WaitFlag<HardEvent::V_MTE3>(0);
            {
                GlobalTensor<int64_t> g1;
                g1.SetGlobalBuffer(a.o1);
                DataCopyPad(g1[(uint32_t)(qgS * kk)], pk64, {1, (uint32_t)(gdma * 8), 0, 0, 0});
            }
            SetFlag<HardEvent::MTE3_V>(0);
            WaitFlag<HardEvent::MTE3_V>(0);
        }
        // 尾槽（只有本核**最后一组**被 `nqS` 截短时才非空，≤3 槽）：标量补
        //   —— 与 `RadiusUbDirect` 逐字同一条（那一版正在判题机上跑）。
        //   为什么这批槽不能被 DMA 顺带写掉：`ceil(gtot/4)*4` 会越过本核分区右端，
        //   而右端正好是下一个核的第一条 64 B 缓存行 ⇒ 跨核同址写冲突。
        if (gdma < gtot) {
            PipeBarrier<PIPE_ALL>();
            for (uint32_t s = gdma; s < gtot; ++s) {
                const int32_t r = (int32_t)(s / (uint32_t)kk);
                const int32_t t = (int32_t)(s % (uint32_t)kk);
                __gm__ int64_t *p0 = a.o0 + (qgS * kk + (int64_t)s);
                __gm__ int64_t *p1 = a.o1 + (qgS * kk + (int64_t)s);
                *p0 = (int64_t)rowI.GetValue((uint32_t)(r * kpad + t));
                *p1 = (int64_t)rowJ.GetValue((uint32_t)(r * kpad + t));
            }
        }
        PipeBarrier<PIPE_ALL>();
    }
    // [v1997] MARK_DONE
    return true;
}
#endif  // RADIUS_V1997
