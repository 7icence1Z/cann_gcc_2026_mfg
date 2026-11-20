import io, shutil
from pathlib import Path

# v110-vec = v102（标量全量窗正确版）+ Tier A 向量路径
#   Tier A 条件：fp32 且 256 <= n <= VEC_NMAX ⇒ x 全量解交错常驻 UB，逐查询用向量一次算完
#   全部 n 个点的 d2、用 ReduceMax 标出"有命中的 64 点块"，命中块才退回标量收尾。
#   其它形状（fp16 / n 太大 / n 太小）继续走标量路径 ⇒ 语义与 v102 完全一致。
src, dst = Path("ops/radius/v102-nobatch"), Path("ops/radius/v110-vec")
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
t = io.open(k, encoding="utf-8").read()

VEC_BLOCK = r'''
// ======== [v110] Tier A：向量路径 ========
//  把 x 整块解交错成三列常驻 UB，然后每条查询用向量单元**一遍算完全部 n 个点**的 d2，
//  用 ReduceMax 标出"有命中的 64 点块"，只有命中块才退回标量收尾（first-K 扫描序原样保留）。
//
//  为什么必须 Gather 解交错：x 是 [N,3] 连续，点的三分量间隔 12 B，而向量搬运算子的最小
//  粒度是 32 B ⇒ DataCopy/DataCopyPad 都取不出列（docs/research/vector_api.md §2.8），
//  只有 Gather（元素级偏移）能取列。
//
//  同步预算（上届实测每次跨流水线排空 ~0.3 µs，必须抠）：每查询只有 2 次 ——
//    S_V（上一查询的标量读结束，向量才好覆盖 d2/tt）+ V_S（ReduceMax 出 gate 后读标量）。
//    解交错阶段每块 1 次 MTE2_V，整段 1 次 PIPE_ALL（哨兵填充）。
using namespace AscendC;

constexpr int64_t VEC_NMAX  = 8192;      // 列常驻上限：3*8192*4 = 96 KB
constexpr int64_t VEC_CHUNK = 1024;      // 解交错块宽
constexpr float   VEC_FAR   = 1.0e30f;   // 补齐哨兵：d2 = inf，永不命中（绝不能用 0，0 会假命中）

template <int DD>
__aicore__ inline void RadiusVecRun(const RadiusCoreArgs &a) {
    const int64_t n  = a.n;
    const int64_t np = ((n + 63) / 64) * 64;              // 64 对齐（块门控单位）
    const int64_t rep = np / 64;                          // gate 个数

    // ---- UB bump 分配（32 B 对齐；不用 TPipe，走官方"静态 Tensor 编程" D900:00101）----
    //   阶段一（解交错）用 raw + idx 共 24 KB；阶段二（逐查询）用 d2 + tt 共 2*np*4 B。
    //   两阶段用的都是同一块 work 区（阶段一的 raw/idx 在阶段二已死）⇒ 取两者较大者。
    uint32_t cur = 0;
    const uint32_t oC0 = cur; cur += (uint32_t)(np * 4);
    const uint32_t oC1 = cur; cur += (uint32_t)(np * 4);
    uint32_t oC2 = 0u;
    if (DD == 3) { oC2 = cur; cur += (uint32_t)(np * 4); }
    const uint32_t oWork = cur;
    const uint32_t oRaw = oWork;                                   // 阶段一
    const uint32_t oIdx = oWork + (uint32_t)(VEC_CHUNK * DD * 4);
    const uint32_t oD2  = oWork;                                   // 阶段二（覆盖 raw/idx）
    const uint32_t oTT  = oWork + (uint32_t)(np * 4);
    const uint32_t oGate = oWork + (uint32_t)(2 * np * 4);
    const uint32_t oTmp  = oGate + (uint32_t)((rep + 1) * 8 * 4) + 64u;
    cur = oTmp + 64u;
    (void)cur;

    LocalTensor<float>    c0(TPosition::VECCALC, oC0, (uint32_t)np);
    LocalTensor<float>    c1(TPosition::VECCALC, oC1, (uint32_t)np);
    LocalTensor<float>    c2(TPosition::VECCALC, oC2, (uint32_t)np);
    LocalTensor<float>    raw(TPosition::VECCALC, oRaw, (uint32_t)(VEC_CHUNK * DD));
    LocalTensor<uint32_t> i0(TPosition::VECCALC, oIdx, (uint32_t)VEC_CHUNK);
    LocalTensor<float>    d2(TPosition::VECCALC, oD2, (uint32_t)np);
    LocalTensor<float>    tt(TPosition::VECCALC, oTT, (uint32_t)np);
    LocalTensor<float>    gg(TPosition::VECCALC, oGate, (uint32_t)((rep + 1) * 8));
    LocalTensor<float>    tp(TPosition::VECCALC, oTmp, 16u);

    // ---- 索引数组：块内**字节**偏移（每核只建一次，三列共用一份）----
    //   ⚠️ Gather 的 srcOffset 与 srcBaseAddr **都是字节域**，不是元素域！
    //   依据：本仓 refs/others/code/op_kernel/linalg_pinv.cpp:63 写
    //   `indices.SetValue(i, i * pitch * sizeof(float))`、:67 写
    //   `Gather(norms, matrix, indices, column * sizeof(float), n)` —— 两处都显式乘 4。
    //   这里把第 0 分量做成 12 字节步长，另两列靠换 srcBaseAddr(0/4/8) 取，省两份索引表。
    for (uint32_t e = 0; e < (uint32_t)VEC_CHUNK; ++e) {
        i0.SetValue(e, e * (uint32_t)(DD * 4));
    }

    // ---- 第一遍：x 分块解交错成三列 ----
    //   先把三列整段填哨兵（整段写，基址对齐；绝不能只写 [n,np) 那段——基址 n 不是 32 B 对齐，
    //   向量写会触发 ACL 507035），再解交错。这样补齐区 d2 = 3*inf² = inf ⇒ 指示恒 0，
    //   不会出现 NaN/垃圾导致的假命中。
    Duplicate(c0, VEC_FAR, (uint32_t)np);
    Duplicate(c1, VEC_FAR, (uint32_t)np);
    if (DD == 3) { Duplicate(c2, VEC_FAR, (uint32_t)np); }
    PipeBarrier<PIPE_ALL>();

    __gm__ float *xgp = reinterpret_cast<__gm__ float *>(a.x);
    GlobalTensor<float> gx;
    gx.SetGlobalBuffer(xgp);                     // 单参数形态：本仓 refs/ascendc-example-celu 实证
    const int64_t fullEnd = (n / VEC_CHUNK) * VEC_CHUNK;
    const bool    hasTail = (fullEnd < n);
    const int64_t nIter = fullEnd / VEC_CHUNK + (hasTail ? 1 : 0);
    for (int64_t it = 0; it < nIter; ++it) {
        // 尾块（只有 1/1024 的情形）优先处理，避免"满块把 raw 整块写满"影响尾块的补齐区观感
        const int64_t base = (hasTail && it == 0) ? fullEnd
                                                  : (it - (hasTail ? 1 : 0)) * VEC_CHUNK;
        {
            const int64_t valid = (n - base < VEC_CHUNK) ? (n - base) : VEC_CHUNK;
            const uint32_t nf = (uint32_t)(valid * DD);
            // DataCopy 的 count 是"元素个数但静默向下取整到 32 B（8 个 fp32）"（文档 §2.2 实测），
            // 尾部残块必须向上取整到 8 的倍数，否则最后几个分量搬不进来（本地桩全绿、真机必 WA）。
            // 向上取整后仍落在 GM 张量最后一个 32 B 块内（Ascend 的 GM 张量按 32 B 对齐分配）⇒ 不越界。
            const uint32_t nf8 = (nf + 7u) & ~7u;
            DataCopy(raw, gx[(uint32_t)(base * DD)], nf8);
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
            LocalTensor<float> v0 = c0[(uint32_t)base];
            Gather(v0, raw, i0, 0u, (uint32_t)valid);
            LocalTensor<float> v1 = c1[(uint32_t)base];
            Gather(v1, raw, i0, 4u, (uint32_t)valid);          // 第 1 分量：基址 +4 B
            if (DD == 3) {
                LocalTensor<float> v2 = c2[(uint32_t)base];
                Gather(v2, raw, i0, 8u, (uint32_t)valid);      // 第 2 分量：基址 +8 B
            }
            PipeBarrier<PIPE_V>();
        }
    }

    // ---- 第二遍：逐查询一遍算完全部点 + 命中块标量收尾 ----
    const int64_t kk = a.k;
    for (int64_t i = a.q0; i < a.q1; ++i) {
        if (!(a.r2 > 0.0f)) { continue; }                     // r <= 0：整段保持 (-1,-1)
        __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + i * DD;
        const float y0 = yf[0];
        const float y1 = yf[1];
        const float y2 = (DD == 3) ? yf[2] : 0.0f;
        const int64_t slot = i * kk;
        const uint32_t cntAll = (uint32_t)np;

        SetFlag<HardEvent::S_V>(0);                           // 上一查询的标量读 → 本查询向量写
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
        // 指示向量 clamp(r2 - d2, 0, 1)，避开 Compare 的 bit 压缩形态（文档 §2.4/§6）
        Muls(tt, d2, -1.0f, cntAll);
        Adds(tt, tt, a.r2, cntAll);
        Maxs(tt, tt, 0.0f, cntAll);
        Mins(tt, tt, 1.0f, cntAll);
        PipeBarrier<PIPE_V>();
        // 规约用 WholeReduceMax（本仓 refs/others/code/op_kernel/linalg_pinv.cpp:70 实证过 7 参形式
        //   `WholeReduceMax(red, prod, mask, 1, 1, 1, 8)`：mask 是 uint64_t[2] 车道位掩码）。
        //   mask[0] 全 1 = fp32 一个 repeat 的 64 个元素全选；dstRepStride=1 ⇒ 结果落在 gg[r*8]。
        uint64_t m64[2] = { ~0ull, 0ull };
        WholeReduceMax(gg, tt, m64, (int32_t)rep, 1, 1, 8);    // 每 64 点一个 gate
        SetFlag<HardEvent::V_S>(0);
        WaitFlag<HardEvent::V_S>(0);
        int64_t cnt = 0;
        bool full = false;
        for (int64_t rb = 0; rb < rep && !full; ++rb) {
            if (gg.GetValue((uint32_t)(rb * 8)) <= 0.0f) { continue; }          // 整块无命中 ⇒ 零成本跳过
            for (uint32_t e = 0; e < 64u; ++e) {
                const uint32_t off = (uint32_t)(rb * 64) + e;
                if (tt.GetValue(off) <= 0.0f) { continue; }
                const int64_t j = rb * 64 + (int64_t)e;
                if (j >= n) { full = true; break; }                       // 补齐区，之后全是假的
                if (a.ignSame && j == i) { continue; }                     // 全局自身配对剔除
                a.o0[slot + cnt] = i;
                a.o1[slot + cnt] = j;
                if (++cnt == kk) { full = true; break; }
            }
        }
    }
}

'''

anchor = "template <int DD, bool FP16>\n__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {"
assert t.count(anchor) == 1
t = t.replace(anchor, VEC_BLOCK + anchor, 1)

old = """    RadiusFillRange(a.o0, a.q0 * a.k, a.q1 * a.k);
    RadiusFillRange(a.o1, a.q0 * a.k, a.q1 * a.k);"""
new = """    RadiusFillRange(a.o0, a.q0 * a.k, a.q1 * a.k);
    RadiusFillRange(a.o1, a.q0 * a.k, a.q1 * a.k);
    // [v110] Tier A 分派：只有"fp32 + n 能整列住进 UB"才走向量路径，其余全部走标量兜底。
    if (!FP16 && a.n >= 256 && a.n <= VEC_NMAX) {
        RadiusVecRun<DD>(a);
        return;
    }"""
assert t.count(old) == 1
t = t.replace(old, new, 1)

io.open(k, "w", encoding="utf-8", newline="\n").write(t)
print("v110 kernel", len(t.encode("utf-8")), "B")
