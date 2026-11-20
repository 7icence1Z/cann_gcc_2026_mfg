// =====================================================================
// [v326-vecgate 骨架]  seg 格（多批 / bx==1 且 by>1）的向量门控扫描
// ---------------------------------------------------------------------
// 这不是一个可提交的包，是**设计骨架**：把 v133-vecsync 的"平面驻留 + 64 点门控"
// 搬到 v325 RadiusScanQuery 的**三段写序**上，并把三处语义（写序 / 早退 / 剔除）
// 逐行对齐到可以逐字节对拍的程度。设计论证见同目录 DESIGN.md，验证见 SHIM.md。
//
// 调用方必须先提供（本头文件不自带任何实现，也不想抢 include 权）：
//   * struct RadiusCoreArgs      —— m k by bx n q0 q1 r r2 ignSame x y px py o0 o1 seg
//   * template<int DD,bool FP16> float RadiusDist2(base, j, y0, y1, y2)
//   * float RadiusHalf2Float(uint16_t)                       （只有 FP16 == true 才用）
//   * void RadiusPut(o0, o1, s, vi, vj, a0, b0, a1, b1)       （写归属过滤，多核必需）
//   * namespace AscendC：LocalTensor / GlobalTensor / DataCopy / Gather / Duplicate /
//     Adds / Muls / Add / Maxs / Mins / PipeBarrier / SetFlag / WaitFlag / WholeReduceMax
//     全部形态逐字取自 op_kernel/radius.cpp（v133）L227-L342，见每处注释的行号。
//
// API 白名单核对（lead 给的清单 vs 本骨架实际用到的）：
//   清单内且本骨架用到: LocalTensor<float>(TPosition::VECCALC,off,cnt) /
//     GlobalTensor<float>::SetGlobalBuffer / DataCopy(dst,src[off],count) /
//     SetFlag+WaitFlag<HardEvent::MTE2_V> / Gather / Adds / Muls / Add / Maxs / Mins /
//     PipeBarrier<PIPE_V> / SetFlag+WaitFlag<HardEvent::V_S> / WholeReduceMax(7 参) /
//     LocalTensor::GetValue
//   清单**外**但 v133 逐字出现过（按 lead 自己的判据「v133 里逐字出现过的形态」应算已跑通）:
//     Duplicate        —— v133 L251-L253
//     PipeBarrier<PIPE_ALL> —— v133 L254
//     SetValue         —— v133 L244（建 Gather 的字节偏移表）
//     SetFlag/WaitFlag<HardEvent::V_MTE2> —— v133 L285-L286（WAR：Gather 读完 raw 才可覆盖）
//   清单外且**没有**真机先例 ⇒ 全部集中在 §FP16 平面 与 §R2，见各处的 [不确定]。
// =====================================================================
namespace segvec {

// ---------------- 编译期常量 ----------------
// VEC_CHUNK 三档 {1024, 2048, 4096} 的预算见 DESIGN.md §e；1024 与 v133 同值。
constexpr int64_t VEC_CHUNK = 1024;
// 列常驻上限。真机 UB = 192 KiB/AIV；本骨架的总额公式见 DesignTotalBytes<DD>()，
// VEC_NMAX = 8192 时 DD=3 占 167,936 B（余 24 KB），是保守档；算术上限是 9536（DD=3）。
constexpr int64_t VEC_NMAX  = 8192;
constexpr float   VEC_FAR   = 1.0e30f;    // 补齐哨兵：平方后溢出成 inf ⇒ 指示恒 0（绝不能填 0）
constexpr int64_t SEGVEC_LL = 0x7FFFFFFFFFFFFFFFLL;

// 门控读取步长（元素）。**这一格只能真机定音，模拟器替代不了**：
//   真机口径 = 2：WholeReduceMax 每次 repeat 输出 2 个元素（max 在 gg[2r]、index 在 gg[2r+1]）。
//   桩口径   = 8：build/vec_shim.h 的 WholeReduceMax 每次 repeat 只写 1 个元素，且按
//                 dstRepStride=1（= 32 B 一格）落在 gg[8r]。
// 两种口径各自内部一致，所以**本地全绿/全红都证明不了**哪边对；v133 就是按 8 读，
// 真机读数被判为门控全错（DESIGN §f R1）。CPU 对拍必须用 8 才能跑通语义，
// 所以 xcheck.py 在装配 TU 时会在本头文件**之前**插入 `#define SEGVEC_GATE_STRIDE 8`。
#ifndef SEGVEC_GATE_STRIDE
#define SEGVEC_GATE_STRIDE 2
#endif

// ---------------- 写序模式 ----------------
// 语义全部来自 ops/radius/v325-multiplex/op_kernel/radius.cpp 的 RadiusScanQuery
// （L209-L335）逐行读出来的，见 DESIGN.md §a 的「第几次被测试」表。
enum SegMode : int {
    MODE_WRAP  = 0,   // bhead=false:  pass0=[xb,n)        ++ pass1=[0,xb)     —— v307/v314/v324
    MODE_BHEAD = 1,   // bhead=true :  pass0=[xb,xbe)      ++ pass1=[0,n)      —— v323/v325 门内
                      //   ⇒ 完整测试序列 = B ++ A ++ [B 再测一遍] ++ C（**不是** B++A++C）
    MODE_PROBE = 2,   // v313 三区: 头=升序[0,n) 的前 ch 个 ++ 尾=[xbe,n) ++ [0,xb)
    MODE_BHEAD_NODUP = 3  // 非出厂变体：B ++ A ++ C（第二段跳过 [xb,xbe)）—— 只用于单变量实验
};

// ---------------- UB 布局 ----------------
// 与 v133 L212-L235 同一套 bump 分配（不用 TPipe，走静态 Tensor 编程）。
struct Plan {
    int64_t  np;      // 64 对齐后的点数
    int64_t  rep;     // 门控个数 = np / 64
    uint32_t oC0, oC1, oC2, oD2, oTT, oGate, oRaw, oIdx, oTmp, total;
};

template <int DD>
__aicore__ inline Plan MakePlan(int64_t n) {
    Plan p;
    p.np  = ((n + 63) / 64) * 64;
    p.rep = p.np / 64;
    uint32_t cur = 0;
    p.oC0 = cur; cur += (uint32_t)(p.np * 4);
    p.oC1 = cur; cur += (uint32_t)(p.np * 4);
    p.oC2 = 0u;
    if (DD == 3) { p.oC2 = cur; cur += (uint32_t)(p.np * 4); }
    // 阶段一（解交错：raw + idx）与阶段二（逐查询：d2 + tt + gate）**共用**这块 work 区：
    // raw/idx 在阶段二已经死了（v133 L217-L224 的同一手法）。
    const uint32_t oWork = cur;
    p.oRaw  = oWork;
    p.oIdx  = oWork + (uint32_t)(VEC_CHUNK * DD * 4);
    p.oD2   = oWork;
    p.oTT   = oWork + (uint32_t)(p.np * 4);
    p.oGate = oWork + (uint32_t)(2 * p.np * 4);
    p.oTmp  = p.oGate + (uint32_t)((p.rep + 1) * 8 * 4) + 64u;
    p.total = p.oTmp + 64u;
    return p;
}

// 预算公式（字节），给 host 侧门控与 DESIGN §e 的表格共用同一份真值：
//   列: 4*np*DD ；阶段二: 8*np + 32*(rep+1) ；阶段一: 4*VEC_CHUNK*(DD+1)
//   total = 4*np*DD + max(8*np + 32*(rep+1) + 128, 4*VEC_CHUNK*(DD+1))
template <int DD>
__aicore__ inline uint32_t DesignTotalBytes(int64_t n) {
    if (n <= 0) { return 0u; }
    const int64_t np = ((n + 63) / 64) * 64;
    const int64_t rep = np / 64;
    const int64_t cols = 4 * np * DD;
    const int64_t p2 = 8 * np + 32 * (rep + 1) + 128;
    const int64_t p1 = 4 * VEC_CHUNK * (DD + 1);
    return (uint32_t)(cols + (p2 > p1 ? p2 : p1));
}

// ---------------- 平面物化（每核一次） ----------------
// fp32：DataCopy 块搬 + Gather 解交错，逐字照抄 v133 L256-L288（真机已跑通）。
//   Gather 的 srcOffset / srcBaseAddr **都是字节域**（v133 L238-L242 的依据链）。
template <int DD>
__aicore__ inline void BuildPlaneF32(const RadiusCoreArgs &a, const Plan &p, int64_t n,
                                     LocalTensor<float> c0, LocalTensor<float> c1,
                                     LocalTensor<float> c2, const LocalTensor<float> &raw,
                                     const LocalTensor<uint32_t> &i0) {
    const uint32_t np = (uint32_t)p.np;
    Duplicate(c0, VEC_FAR, np);
    Duplicate(c1, VEC_FAR, np);
    if (DD == 3) { Duplicate(c2, VEC_FAR, np); }
    PipeBarrier<PIPE_ALL>();

    __gm__ float *xgp = reinterpret_cast<__gm__ float *>(a.x);
    GlobalTensor<float> gx;
    gx.SetGlobalBuffer(xgp);
    const int64_t fullEnd = (n / VEC_CHUNK) * VEC_CHUNK;
    const bool    hasTail = (fullEnd < n);
    const int64_t nIter   = fullEnd / VEC_CHUNK + (hasTail ? 1 : 0);
    for (int64_t it = 0; it < nIter; ++it) {
        const int64_t base = (hasTail && it == 0) ? fullEnd
                                                  : (it - (hasTail ? 1 : 0)) * VEC_CHUNK;
        const int64_t valid = (n - base < VEC_CHUNK) ? (n - base) : VEC_CHUNK;
        const uint32_t nf  = (uint32_t)(valid * DD);
        // DataCopy 的 count 静默向下取整到 32 B（8 个 fp32）⇒ 尾块必须向上取整到 8 的倍数，
        // 否则最后几个分量搬不进来（v133 L269-L272 的真机实证：本地全绿、真机必 WA）。
        // [不确定] R3-1：向上取整 ⇒ 尾块最多**越过 x 末尾 32 B**（GM 越界读）。v133 同形态。
        //   若真机报 ACL 507035 / 读到脏数据，改成"尾块只搬 32 B 对齐的前缀 + 剩余点到点标量读 GM"。
        const uint32_t nf8 = (nf + 7u) & ~7u;
        DataCopy(raw, gx[(uint32_t)(base * DD)], nf8);
        SetFlag<HardEvent::MTE2_V>(0);
        WaitFlag<HardEvent::MTE2_V>(0);
        LocalTensor<float> v0 = c0[(uint32_t)base];
        Gather(v0, raw, i0, 0u, (uint32_t)valid);
        LocalTensor<float> v1 = c1[(uint32_t)base];
        Gather(v1, raw, i0, 4u, (uint32_t)valid);         // 第 1 分量：基址 +4 B
        if (DD == 3) {
            LocalTensor<float> v2 = c2[(uint32_t)base];
            Gather(v2, raw, i0, 8u, (uint32_t)valid);     // 第 2 分量：基址 +8 B
        }
        PipeBarrier<PIPE_V>();
        SetFlag<HardEvent::V_MTE2>(0);   // WAR：本块 Gather 读完 raw 前，下一块 DataCopy 不得覆盖
        WaitFlag<HardEvent::V_MTE2>(0);
    }
}

// fp16：**这条路是骨架里唯一没有真机先例的物化路径**，见 DESIGN §f 风险 R6。
//   动机：门控必须在 fp32 上算（题面/参考实现都是 fp16→fp32 后再做 fp32 距离），
//   而允许的 API 清单里没有 Cast，所以这里走「块搬 half 进 UB + 标量解码写 fp32 平面」。
//   代价：每核每点 DD 次 UB 标量读 + 3 次 UB 标量写（一次性，被 M 条查询摊薄）。
template <int DD>
__aicore__ inline void BuildPlaneF16(const RadiusCoreArgs &a, const Plan &p, int64_t n,
                                     LocalTensor<float> c0, LocalTensor<float> c1,
                                     LocalTensor<float> c2, const int64_t mode) {
    // [不确定] R6-1：LocalTensor<uint16_t> 作为 DataCopy 的 UB 目的 + GetValue 半精度元素读。
    //   v133 里没有 fp16 平面（它只对 !FP16 开门），所以这一形态没有真机先例。
    //   最小探针（真机一次就够）：搬 16 个 half 进 UB，逐个 RadiusHalf2Float(GetValue(i))
    //   与 GM 标量读的结果比，全等即通过。
    // [不确定] R6-2：标量 SetValue 写 UB 之后，向量单元读同一块，需要 S_V 同步。
    //   v133 L244 有 SetValue（只写索引表、随后被 Gather 读，同一 PIPE_V 内），
    //   但"标量写值 → 向量读值"这一跨流水线形态没有先例。SETFLAG 用 S_V（清单内）。
    //   最小探针：写 64 个模式化浮点后 SetFlag/WaitFlag<S_V>，用 Adds 读回再 WholeReduceMax，
    //   结果不等于标量期望值就说明 S_V 不够（要换 PIPE_ALL 或别的手段）。
    LocalTensor<uint16_t> rh(TPosition::VECCALC, p.oRaw, (uint32_t)(VEC_CHUNK * DD));
    __gm__ uint16_t *xhp = reinterpret_cast<__gm__ uint16_t *>(a.x);
    GlobalTensor<uint16_t> gx;
    gx.SetGlobalBuffer(xhp);
    const int64_t fullEnd = (n / VEC_CHUNK) * VEC_CHUNK;
    const bool    hasTail = (fullEnd < n);
    const int64_t nIter   = fullEnd / VEC_CHUNK + (hasTail ? 1 : 0);
    for (int64_t it = 0; it < nIter; ++it) {
        const int64_t base = (hasTail && it == 0) ? fullEnd
                                                  : (it - (hasTail ? 1 : 0)) * VEC_CHUNK;
        const int64_t valid = (n - base < VEC_CHUNK) ? (n - base) : VEC_CHUNK;
        const uint32_t nf   = (uint32_t)(valid * DD);
        const uint32_t nf16 = (nf + 15u) & ~15u;   // fp16 的 32 B = 16 个元素
        DataCopy(rh, gx[(uint32_t)(base * DD)], nf16);
        SetFlag<HardEvent::MTE2_V>(0);
        WaitFlag<HardEvent::MTE2_V>(0);
        for (int64_t e = 0; e < valid; ++e) {
            const uint32_t so = (uint32_t)(e * DD);
            c0.SetValue((uint32_t)(base + e), RadiusHalf2Float(rh.GetValue(so + 0u)));
            c1.SetValue((uint32_t)(base + e), RadiusHalf2Float(rh.GetValue(so + 1u)));
            if (DD == 3) {
                c2.SetValue((uint32_t)(base + e), RadiusHalf2Float(rh.GetValue(so + 2u)));
            }
        }
        SetFlag<HardEvent::V_MTE2>(0);   // WAR：标量解码读完 rh 前，下一块 DataCopy 不得覆盖
        WaitFlag<HardEvent::V_MTE2>(0);
    }
    // 补齐区：先 Duplicate 哨兵，再进解码循环会破坏顺序 ⇒ 这里放在前面统一填充。
    //   （补填在解码之后会盖掉真数据，所以放在循环外、解码前，见下方调用点）
    (void)mode;
    SetFlag<HardEvent::S_V>(0);          // 标量写平面 → 向量读平面
    WaitFlag<HardEvent::S_V>(0);
}

// ---------------- 单查询门控（d2 / 指示向量 / 64 点 gate） ----------------
// 全盘只算一次，三段（pass0/pass1/头尾）复用同一份 tt 与 gg。
template <int DD>
__aicore__ inline void GateForQuery(float y0, float y1, float y2, float r2,
                                    const Plan &p,
                                    const LocalTensor<float> &c0, const LocalTensor<float> &c1,
                                    const LocalTensor<float> &c2, const LocalTensor<float> &d2,
                                    const LocalTensor<float> &tt, const LocalTensor<float> &gg) {
    const uint32_t cntAll = (uint32_t)p.np;
    // r2s = r2*1.01 + 1e-30：指示集合是**真命中集合的超集**（v131/v133 L292 同一式子）。
    //   1% 的余量远大于 fp32 舍入（相对 1e-7），所以"tt<=0 ⇒ 一定不命中"是可证的。
    const float r2s = r2 * 1.01f + 1e-30f;
    SetFlag<HardEvent::S_V>(0);          // 上一条查询的标量读（tt / gg）→ 本条查询的向量写
    WaitFlag<HardEvent::S_V>(0);
    Adds(d2, c0, -y0, cntAll);
    Mul(d2, d2, d2, cntAll);
    Adds(tt, c1, -y1, cntAll);
    Mul(tt, tt, tt, cntAll);
    Add(d2, d2, tt, cntAll);
    if (DD == 3) {
        Adds(tt, c2, -y2, cntAll);
        Mul(tt, tt, tt, cntAll);
        Add(d2, d2, tt, cntAll);
    }
    PipeBarrier<PIPE_V>();
    // 指示向量 clamp(r2s - d2, 0, 1)：避开 Compare 的 bit 压缩形态（v133 L331-L335）
    Muls(tt, d2, -1.0f, cntAll);
    Adds(tt, tt, r2s, cntAll);
    Maxs(tt, tt, 0.0f, cntAll);
    Mins(tt, tt, 1.0f, cntAll);
    PipeBarrier<PIPE_V>();
    // [坑] WholeReduceMax 的输出布局：**每次 repeat 写 2 个元素**（max 在 gg[2r]、
    //   index 在 gg[2r+1]）⇒ 读 gate 用 gg[rb*2]（= rb*SEGVEC_GATE_STRIDE，见上方开关）。
    //   依据：v133 L341 写的是 `WholeReduceMax(gg, tt, m64, rep, 1, 1, 8)` 却在 L349 读
    //   `gg.GetValue(rb*8)`（把 dstRepStride=1 当成"每 repeat 占 8 个 float 即 32 B"），
    //   真机上那一发读出门控全错 ⇒ WA。本骨架按 2 元素/repeat 读，且 gg 的**分配**仍按
    //   32 B/repeat（32*(rep+1) 字节）留足，两种解释下都不会越界。
    uint64_t m64[2] = { ~0ull, 0ull };
    WholeReduceMax(gg, tt, m64, (int32_t)p.rep, 1, 1, 8);
    SetFlag<HardEvent::V_S>(0);          // 向量出 gate → 标量读 gate / tt
    WaitFlag<HardEvent::V_S>(0);
}

// ---------------- 一段窗口的标量收尾（门控已被 GateForQuery 算好） ----------------
// 语义逐条对齐 v325 RadiusScanQuery L274-L317：
//   j 升序、命中即写、攒满 cap 就停、写过滤交给 RadiusPut。
//   countOnly=true ⇒ 只数不写（v313 三区语义的"数本批命中数 c"那一步用它）。
template <int DD, bool FP16>
__aicore__ inline bool ScanWindow(const RadiusCoreArgs &a, int64_t i,
                                  float y0, float y1, float y2,
                                  int64_t xs, int64_t xe,
                                  const LocalTensor<float> &tt, const LocalTensor<float> &gg,
                                  int64_t cap, int64_t slot, int64_t &cnt,
                                  int64_t a0, int64_t b0, int64_t a1, int64_t b1,
                                  bool countOnly) {
    if (xe <= xs) { return false; }
    if (cnt >= cap) { return true; }
    // 块边界与段边界不对齐 ⇒ 每个块只处理与自己相交的那段窗口：
    //   win = [max(xs, rb*64), min(xe, rb*64+64))，块外整块零成本跳过。
    const int64_t rb0 = xs >> 6;
    const int64_t rb1 = (xe - 1) >> 6;
    for (int64_t rb = rb0; rb <= rb1; ++rb) {
        if (gg.GetValue((uint32_t)(rb * SEGVEC_GATE_STRIDE)) <= 0.0f) { continue; }  // 整块无指示 ⇒ 零成本跳过
        int64_t lo = rb << 6;
        int64_t hi = lo + 64;
        if (lo < xs) { lo = xs; }
        if (hi > xe) { hi = xe; }
        for (int64_t j = lo; j < hi; ++j) {
            if (tt.GetValue((uint32_t)j) <= 0.0f) { continue; }      // 指示为 0 ⇒ 可证不命中
            if (a.ignSame && j == i) { continue; }                   // 剔除：**全局号** j == i
            // 精确复核：与标量路径同一个 RadiusDist2 ⇒ fp32 下与 tt 的判据逐位一致，
            //   这一步在 fp32 上是冗余保险，在 fp16 上是必需的（平面已解码成 fp32）。
            if (!(RadiusDist2<DD, FP16>(a.x, j, y0, y1, y2) <= a.r2)) { continue; }
            if (countOnly) { ++cnt; if (cnt >= cap) { return true; } continue; }
            RadiusPut(a.o0, a.o1, slot + cnt, i, j, a0, b0, a1, b1);
            if (++cnt >= cap) { return true; }                       // 收满 ⇒ 提前退出
        }
    }
    return false;
}

// ---------------- 主入口 ----------------
// 处理查询区间 [qs0, qs1) 的全部行，返回 true = 已全部处理；
// 返回 false = 本骨架不管（n 超预算 / k<=0 / r<=0），调用方**必须**回退到标量路径。
template <int DD, bool FP16>
__aicore__ inline bool RadiusVecGateSeg(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                        int64_t a0, int64_t b0, int64_t a1, int64_t b1,
                                        int64_t mode) {
    const int64_t n = a.n;
    if (qs0 >= qs1) { return true; }
    if (n <= 0 || n > VEC_NMAX) { return false; }      // 风险 R7：超预算 ⇒ 交回标量
    if (a.k <= 0) { return false; }
    if (a.bx < 1) { return false; }
    // C3：r<=0 ⇒ 无命中。但**槽位仍要写 (-1,-1)** —— v325 的收尾填充在 L332，
    //   位于 `if (r>0||r2>0)` 块**之外**，所以 r<=0 这条路径照样把 K 个槽填成 (-1,-1)。
    //   骨架里必须复刻这一点（只在 r<=0 时跳过平面与门控，收尾填充照做）。
    const bool active = (a.r > 0.0f) || (a.r2 > 0.0f);
    if (!active) {
        for (int64_t i = qs0; i < qs1; ++i) {
            const int64_t slot0 = i * a.k;
            for (int64_t c = 0; c < a.k; ++c) {
                RadiusPut(a.o0, a.o1, slot0 + c, -1, -1, a0, b0, a1, b1);
            }
        }
        return true;
    }
    const Plan p = MakePlan<DD>(n);
    if (p.total > (uint32_t)(192u * 1024u)) { return false; }   // 编译期也会被上面的 NMAX 挡住

    LocalTensor<float> c0(TPosition::VECCALC, p.oC0, (uint32_t)p.np);
    LocalTensor<float> c1(TPosition::VECCALC, p.oC1, (uint32_t)p.np);
    LocalTensor<float> c2(TPosition::VECCALC, p.oC2, (uint32_t)p.np);
    LocalTensor<float> raw(TPosition::VECCALC, p.oRaw, (uint32_t)(VEC_CHUNK * DD));
    LocalTensor<uint32_t> i0(TPosition::VECCALC, p.oIdx, (uint32_t)VEC_CHUNK);
    LocalTensor<float> d2(TPosition::VECCALC, p.oD2, (uint32_t)p.np);
    LocalTensor<float> tt(TPosition::VECCALC, p.oTT, (uint32_t)p.np);
    LocalTensor<float> gg(TPosition::VECCALC, p.oGate, (uint32_t)((p.rep + 1) * 8));

    // 索引表：块内**字节**偏移（每核只建一次，三列共用一份；v133 L243-L245）
    for (uint32_t e = 0; e < (uint32_t)VEC_CHUNK; ++e) {
        i0.SetValue(e, e * (uint32_t)(DD * 4));
    }
    if (FP16) {
        Duplicate(c0, VEC_FAR, (uint32_t)p.np);
        Duplicate(c1, VEC_FAR, (uint32_t)p.np);
        if (DD == 3) { Duplicate(c2, VEC_FAR, (uint32_t)p.np); }
        PipeBarrier<PIPE_ALL>();
        BuildPlaneF16<DD>(a, p, n, c0, c1, c2, mode);
    } else {
        BuildPlaneF32<DD>(a, p, n, c0, c1, c2, raw, i0);
    }

    // y 批游标：二分起头 + 随 i 单调前进（与 v325 L503-L517 同一套）。
    // 注意 v325 在"越界查询"分支里把 b 直接改写成 bx-1（L552），靠下一轮 while 的
    // 单调前进把它恢复到真批号 —— 那个恢复是**可证的**（见 DESIGN §a 末的引理），
    // 所以这里保留独立的真批号 bcur，越界钳位只在 beff 上做，不污染游标。
    int64_t bcur = 0;
    if (a.by > 0) {
        int64_t lo = 0;
        int64_t hi = a.by - 1;
        while (lo < hi) {
            const int64_t mid = (lo + hi + 1) >> 1;
            if (a.py[mid] <= qs0) { lo = mid; } else { hi = mid - 1; }
        }
        bcur = lo;
    }
    for (int64_t i = qs0; i < qs1; ++i) {
        while ((bcur + 1) < a.by && a.py[bcur + 1] <= i) { ++bcur; }
        int64_t xb = 0;
        int64_t xbe = 0;
        if (a.seg) {
            const int64_t beff = (bcur < a.bx) ? bcur : (a.bx - 1);   // v318：越界钳到末批
            xb  = a.px[beff];
            xbe = a.px[beff + 1];
        }
        // 查询行 y[i, :] 解码（与 v325 L558-L572 同一写法）
        float y0 = 0.0f;
        float y1 = 0.0f;
        float y2 = 0.0f;
        if (FP16) {
            __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + i * DD;
            y0 = RadiusHalf2Float(yh[0]);
            y1 = RadiusHalf2Float(yh[1]);
            if (DD == 3) { y2 = RadiusHalf2Float(yh[2]); }
        } else {
            __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + i * DD;
            y0 = yf[0];
            y1 = yf[1];
            if (DD == 3) { y2 = yf[2]; }
        }
        GateForQuery<DD>(y0, y1, y2, a.r2, p, c0, c1, c2, d2, tt, gg);

        const int64_t slot = i * a.k;
        int64_t cnt = 0;
        const bool useProbe = (mode == MODE_PROBE) && (xbe > xb) && (n > 0);
        if (useProbe) {
            // v313 三区（v325 L231-L262）：头 = 全数组升序的前 ch 个，尾 = [xbe,n) ++ [0,xb)
            int64_t c = 0;
            ScanWindow<DD, FP16>(a, i, y0, y1, y2, xb, xbe, tt, gg, SEGVEC_LL, slot, c,
                                 a0, b0, a1, b1, true);
            const int64_t ch = (c < a.k) ? c : a.k;
            if (ch > 0) {
                ScanWindow<DD, FP16>(a, i, y0, y1, y2, 0, n, tt, gg, ch, slot, cnt,
                                     a0, b0, a1, b1, false);
            }
            if (cnt < a.k) {
                ScanWindow<DD, FP16>(a, i, y0, y1, y2, xbe, n, tt, gg, a.k, slot, cnt,
                                     a0, b0, a1, b1, false);
            }
            if (cnt < a.k) {
                ScanWindow<DD, FP16>(a, i, y0, y1, y2, 0, xb, tt, gg, a.k, slot, cnt,
                                     a0, b0, a1, b1, false);
            }
        } else if (mode == MODE_WRAP) {
            // bhead=false：pass0=[xb,n) ++ pass1=[0,xb) —— 每个 j 恰好被测试一次
            ScanWindow<DD, FP16>(a, i, y0, y1, y2, xb, n, tt, gg, a.k, slot, cnt,
                                 a0, b0, a1, b1, false);
            if (cnt < a.k) {
                ScanWindow<DD, FP16>(a, i, y0, y1, y2, 0, xb, tt, gg, a.k, slot, cnt,
                                     a0, b0, a1, b1, false);
            }
        } else if (mode == MODE_BHEAD_NODUP) {
            // 非出厂：B ++ A ++ C（第二段跳过已经写过的 [xb,xbe)）
            ScanWindow<DD, FP16>(a, i, y0, y1, y2, xb, xbe, tt, gg, a.k, slot, cnt,
                                 a0, b0, a1, b1, false);
            if (cnt < a.k) {
                ScanWindow<DD, FP16>(a, i, y0, y1, y2, 0, xb, tt, gg, a.k, slot, cnt,
                                     a0, b0, a1, b1, false);
            }
            if (cnt < a.k) {
                ScanWindow<DD, FP16>(a, i, y0, y1, y2, xbe, n, tt, gg, a.k, slot, cnt,
                                     a0, b0, a1, b1, false);
            }
        } else {
            // MODE_BHEAD（出厂）：pass0=[xb,xbe) ++ pass1=[0,n) ⇒ 序列 = B ++ A ++ B ++ C。
            //   **不要**在这里"顺手"跳过已经写过的 j：那会与出厂标量实现分岔（DESIGN §c）。
            ScanWindow<DD, FP16>(a, i, y0, y1, y2, xb, xbe, tt, gg, a.k, slot, cnt,
                                 a0, b0, a1, b1, false);
            if (cnt < a.k) {
                ScanWindow<DD, FP16>(a, i, y0, y1, y2, 0, n, tt, gg, a.k, slot, cnt,
                                     a0, b0, a1, b1, false);
            }
        }
        // 空槽收尾：(-1,-1)（C6）。slot 过滤同样交给 RadiusPut。
        for (int64_t c = cnt; c < a.k; ++c) {
            RadiusPut(a.o0, a.o1, slot + c, -1, -1, a0, b0, a1, b1);
        }
    }
    return true;
}

}  // namespace segvec
