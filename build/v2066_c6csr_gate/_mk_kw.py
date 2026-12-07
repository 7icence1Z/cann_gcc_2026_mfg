# -*- coding: utf-8 -*-
"""[v2066] 生成 op_kernel/radius.cpp 的 kW(k%8!=0) 写回补丁（原地、保 LF、逐处断言）。"""
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KER = ROOT / "ops" / "radius" / "v2066-c6-2dgrid" / "op_kernel" / "radius.cpp"

src = io.open(KER, "r", encoding="utf-8", newline="").read()
assert "\r" not in src, "CRLF found"
n0 = len(src.encode("utf-8"))

EDITS = []


def rep(old, new, tag):
    EDITS.append((old, new, tag))


# ---------------- E2：入场门 + kW/rst/qa ----------------
rep(
    """    if (a.k < 32 || (a.k & 7) != 0 || a.k > 2048) { return false; }
""",
    """    // [v2066] kW 档（k%8 != 0）：只给 D=2/fp32/单批、n<=8192、k<=31 开（rst = ceil8(k) 行槽）。
    const bool kW = ((a.k & 7) != 0);
    if (kW) {
        if (!((DD == 2) && !FP16 && a.k >= 9 && a.k <= 31 && a.n >= 4096 && a.n <= 8192)) { return false; }
    } else if (a.k < 32 || a.k > 2048) { return false; }
""",
    "E2a gate",
)

rep(
    """    const int32_t kk8 = (int32_t)kk;
    const int64_t q0 = m * a.bid / 40, q1 = m * (a.bid + 1) / 40;
""",
    """    const int32_t rst = kW ? (((int32_t)kk + 7) & ~7) : (int32_t)kk;   // kW 行槽数（rst % 8 == 0 ⇒ 32 B）
    const int32_t kk8 = rst;
    // [v2066] kW：块首按 qa = 4/gcd(kk,4) 下取整 ⇒ 每块紧行落点 (q0+tb)*kk*8 均 32 B 对齐（末核收到 m）
    const int32_t qa = kW ? ((((int32_t)kk & 3) == 0) ? 1 : (((((int32_t)kk) & 1) == 0) ? 2 : 4)) : 1;
    const int64_t q0r = m * a.bid / 40, q1r = m * (a.bid + 1) / 40;
    const int64_t q0 = (q0r / qa) * qa, q1 = (a.bid == 39) ? m : (q1r / qa) * qa;
""",
    "E2b rst/qa",
)

# ---------------- E3：预算 + stOff ----------------
rep(
    """    uint64_t oTot = 40ull * 8ull * 4ull + 2ull * histB + (uint64_t)npA * pSE + (uint64_t)nqA * qStep;
    if (haloG) { oTot += 2ull * htB; }
    if (oTot + 32ull > (uint64_t)m * (uint64_t)kk * 8ull) {
        haloG = false; pSE = pStep;
        oTot = 40ull * 8ull * 4ull + 2ull * histB + (uint64_t)npA * pSE + (uint64_t)nqA * qStep;
        if (oTot + 32ull > (uint64_t)m * (uint64_t)kk * 8ull) { return false; }
    }
""",
    """    // [v2066] kW 追加「o0 尾部 staging」：每查询 rst 个 int32（32 B 对齐步长），一并计入预算。
    const uint64_t stB = kW ? ((4ull * (uint64_t)rst * (uint64_t)m + 31ull) & ~31ull) : 0ull;
    const uint64_t oTB = 40ull * 8ull * 4ull + 2ull * histB + (uint64_t)nqA * qStep + stB;
    uint64_t oTot = oTB + (uint64_t)npA * pSE;
    if (haloG) { oTot += 2ull * htB; }
    if (oTot + 32ull > (uint64_t)m * (uint64_t)kk * 8ull) {
        haloG = false; pSE = pStep;
        oTot = oTB + (uint64_t)npA * pSE;
        if (oTot + 32ull > (uint64_t)m * (uint64_t)kk * 8ull) { return false; }
    }
""",
    "E3a budget",
)

rep(
    """    const uint64_t hcOff = o; if (haloG) { o += htB; }
    (void)cEq;
""",
    """    const uint64_t hcOff = o; if (haloG) { o += htB; }
    const uint64_t stOff = o; if (kW) { o += stB; }
    (void)cEq;
""",
    "E3b stOff",
)

# ---------------- E4：gST ----------------
rep(
    """    GlobalTensor<int64_t> gO0, gO1;
    gO0.SetGlobalBuffer(a.o0);
    gO1.SetGlobalBuffer(a.o1);
""",
    """    GlobalTensor<int64_t> gO0, gO1;
    gO0.SetGlobalBuffer(a.o0);
    gO1.SetGlobalBuffer(a.o1);
    // [v2066] kW 行 staging：`o0` 尾部 [stOff, stOff+stB)，每查询 rst 个 int32（基址 qi*rst*4 是 32 B 整数倍）
    GlobalTensor<int32_t> gST;
    gST.SetGlobalBuffer(reinterpret_cast<__gm__ int32_t *>(b0 + stOff));
""",
    "E4 gST",
)

# ---------------- E5：阶段 5 · 密格批尾 ----------------
rep(
    """                    PipeBarrier<PIPE_ALL>();          // S 写 `rw` / V 写 `row32` -> V `Cast` 读
                    Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8));
                    PipeBarrier<PIPE_V>();
                    //   `Cast`(V) -> `DataCopyPad`(MTE3) 跨队列，`PIPE_V` 管不到 ⇒ 密切 V_MTE3 事件对
                    SetFlag<HardEvent::V_MTE3>(0);
                    WaitFlag<HardEvent::V_MTE3>(0);
                    for (int32_t tq = 0; tq < nb; ++tq) {
                        const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));
                        DataCopyPad(gO1[(uint32_t)(qi * kk)], u.row64()[(uint32_t)(tq * kk8)],
                                    {1u, (uint32_t)(kk8 * 8), 0u, 0u, 0u});
                    }
""",
    """                    PipeBarrier<PIPE_ALL>();          // S 写 `rw` / V 写 `row32` -> 读
                    if (!kW) {
                        Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8));
                        PipeBarrier<PIPE_V>();
                    }
                    //   `Cast`(V) -> `DataCopyPad`(MTE3) 跨队列，`PIPE_V` 管不到 ⇒ 密切 V_MTE3 事件对
                    SetFlag<HardEvent::V_MTE3>(0);
                    WaitFlag<HardEvent::V_MTE3>(0);
                    for (int32_t tq = 0; tq < nb; ++tq) {
                        const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));
                        if (kW) {
                            //   [v2066] kW：整行 int32 落 o0 尾部 staging（rst 槽，省掉 Cast）
                            DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32[(uint32_t)(tq * kk8)],
                                        {1u, (uint32_t)(rst * 4), 0u, 0u, 0u});
                        } else {
                            DataCopyPad(gO1[(uint32_t)(qi * kk)], u.row64()[(uint32_t)(tq * kk8)],
                                        {1u, (uint32_t)(kk8 * 8), 0u, 0u, 0u});
                        }
                    }
""",
    "E5 siteA",
)

# ---------------- E6：阶段 5 · 光环超密格兜底 ----------------
rep(
    """                    PipeBarrier<PIPE_ALL>();
                    Cast(u.row64(), u.row32, RoundMode::CAST_NONE, kk8);
                    PipeBarrier<PIPE_V>();
                    SetFlag<HardEvent::V_MTE3>(0);
                    WaitFlag<HardEvent::V_MTE3>(0);
                    DataCopyPad(gO1[(uint32_t)slot], u.row64(), {1u, (uint32_t)(kk8 * 8), 0u, 0u, 0u});
                    pCN[(uint32_t)qi] = (float)(int32_t)cnt;
""",
    """                    PipeBarrier<PIPE_ALL>();
                    if (kW) {
                        DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32, {1u, (uint32_t)(rst * 4), 0u, 0u, 0u});
                    } else {
                        Cast(u.row64(), u.row32, RoundMode::CAST_NONE, kk8);
                        PipeBarrier<PIPE_V>();
                        SetFlag<HardEvent::V_MTE3>(0);
                        WaitFlag<HardEvent::V_MTE3>(0);
                        DataCopyPad(gO1[(uint32_t)slot], u.row64(), {1u, (uint32_t)(kk8 * 8), 0u, 0u, 0u});
                    }
                    pCN[(uint32_t)qi] = (float)(int32_t)cnt;
""",
    "E6 siteB",
)

# ---------------- E7：阶段 5 · 标量精确路 ----------------
rep(
    """                    PipeBarrier<PIPE_ALL>();      // S 写 row32 → V 读
                    Cast(u.row64(), u.row32, RoundMode::CAST_NONE, kk8);
                    PipeBarrier<PIPE_V>();
                    SetFlag<HardEvent::V_MTE3>(0);
                    WaitFlag<HardEvent::V_MTE3>(0);
                    DataCopyPad(gO1[(uint32_t)slot], u.row64(), {1u, (uint32_t)(kk8 * 8), 0u, 0u, 0u});
                    pCN[(uint32_t)qi] = (float)(int32_t)cnt;
""",
    """                    PipeBarrier<PIPE_ALL>();      // S 写 row32 → 读
                    if (kW) {
                        DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32, {1u, (uint32_t)(rst * 4), 0u, 0u, 0u});
                    } else {
                        Cast(u.row64(), u.row32, RoundMode::CAST_NONE, kk8);
                        PipeBarrier<PIPE_V>();
                        SetFlag<HardEvent::V_MTE3>(0);
                        WaitFlag<HardEvent::V_MTE3>(0);
                        DataCopyPad(gO1[(uint32_t)slot], u.row64(), {1u, (uint32_t)(kk8 * 8), 0u, 0u, 0u});
                    }
                    pCN[(uint32_t)qi] = (float)(int32_t)cnt;
""",
    "E7 siteC",
)

# ---------------- E8：阶段 5 · 邻域全空格 ----------------
rep(
    """                    Duplicate(u.row32, (int32_t)-1, (uint32_t)(nb * kk8));
                    PipeBarrier<PIPE_V>();
                    Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8));
                    PipeBarrier<PIPE_V>();
                    SetFlag<HardEvent::V_MTE3>(0);
                    WaitFlag<HardEvent::V_MTE3>(0);
                    for (int32_t t = 0; t < nb; ++t) {
                        const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(t0 + t));
                        DataCopyPad(gO1[(uint32_t)(qi * kk)], u.row64()[(uint32_t)(t * kk8)],
                                    {1u, (uint32_t)(kk8 * 8), 0u, 0u, 0u});
                        pCN[(uint32_t)qi] = 0.0f;
                    }
""",
    """                    Duplicate(u.row32, (int32_t)-1, (uint32_t)(nb * kk8));
                    PipeBarrier<PIPE_V>();
                    if (!kW) {
                        Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8));
                        PipeBarrier<PIPE_V>();
                    }
                    SetFlag<HardEvent::V_MTE3>(0);
                    WaitFlag<HardEvent::V_MTE3>(0);
                    for (int32_t t = 0; t < nb; ++t) {
                        const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(t0 + t));
                        if (kW) {
                            DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32[(uint32_t)(t * kk8)],
                                        {1u, (uint32_t)(rst * 4), 0u, 0u, 0u});
                        } else {
                            DataCopyPad(gO1[(uint32_t)(qi * kk)], u.row64()[(uint32_t)(t * kk8)],
                                        {1u, (uint32_t)(kk8 * 8), 0u, 0u, 0u});
                        }
                        pCN[(uint32_t)qi] = 0.0f;
                    }
""",
    "E8 siteD",
)

# ---------------- E9：阶段 6 · kW 压实写回 ----------------
rep(
    """    if (rowB > 64) { rowB = 64; }        // [v2051] 记账栈数组上界（`kk8 >= 32` ⇒ 实际上 <= 64，恒不触发）
""",
    """    if (rowB > 64) { rowB = 64; }        // [v2051] 记账栈数组上界（`kk8 >= 32` ⇒ 实际上 <= 64，恒不触发）
    // ===== [v2066] kW 写回：把 staging / 行缓冲里 rst 槽的行按周期掩码压成 kk 槽紧行 =====
    //   阶段 5 已把每条查询的整行 int32 落在 `o0` 尾部 staging；本块先用掩码压实 + `Cast` + 一次 DMA
    //   落 o1，再 sync#6，最后写 o0（那时覆写 staging 区才安全）。kW 只由 tiling 标量算 ⇒ 40 核同值。
    if (kW) {
        rowB = (rowB / qa) * qa; if (rowB < qa) { rowB = qa; }
        const int32_t nwp = (rst == 24) ? 3 : 1;     // 32 位字内的整周期数（rst ∈ {16,24,32}）
        int32_t pat[3]; pat[0] = 0; pat[1] = 0; pat[2] = 0;
        for (int32_t p = 0; p < nwp * 32; ++p) {
            if ((p % rst) < (int32_t)kk) { pat[p >> 5] |= (int32_t)(1u << (uint32_t)(p & 31)); }
        }
        LocalTensor<int32_t> mw = u.msk.template ReinterpretCast<int32_t>();
        for (int32_t t = 0; t < ((rowB * rst + 31) >> 5); ++t) { mw.SetValue((uint32_t)t, pat[t % nwp]); }
        PipeBarrier<PIPE_ALL>();
        for (int32_t tb = 0; tb < (int32_t)nq; tb += rowB) {
            int32_t nb = (int32_t)nq - tb; if (nb > rowB) { nb = rowB; }
            DataCopyPad(u.row32, gST[(uint32_t)((q0 + tb) * rst)],
                        {1u, (uint32_t)(nb * rst * 4), 0u, 0u, 0u}, padF);
            PipeBarrier<PIPE_ALL>();
            uint64_t nh = 0;
            GatherMask(u.spA.template ReinterpretCast<int32_t>(), u.row32,
                       u.msk.template ReinterpretCast<uint32_t>(), true, (uint32_t)(nb * rst), {1, 1, 0, 0}, nh);
            PipeBarrier<PIPE_V>();
            Cast(u.row64(), u.spA.template ReinterpretCast<int32_t>(), RoundMode::CAST_NONE,
                 (uint32_t)(nb * (int32_t)kk));
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE3>(0);
            WaitFlag<HardEvent::V_MTE3>(0);
            DataCopyPad(gO1[(uint32_t)((q0 + tb) * kk)], u.row64(),
                        {1u, (uint32_t)(nb * (int32_t)kk * 8), 0u, 0u, 0u});
            SetFlag<HardEvent::MTE3_V>(0);
            WaitFlag<HardEvent::MTE3_V>(0);
        }
        PipeBarrier<PIPE_ALL>();
        syncAll();                       // #6（kW 专属；门是 tiling 标量 ⇒ 40 核一致）
    }
""",
    "E9a kW stage6a",
)

rep(
    """        PipeBarrier<PIPE_ALL>();              // S 补 -1 / V 铺 qi → V `Cast` 读
        Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8));
        PipeBarrier<PIPE_V>();
        SetFlag<HardEvent::V_MTE3>(0);        // `Cast`(V) → `DataCopyPad`(MTE3) 跨队列，PIPE_V 管不到
        WaitFlag<HardEvent::V_MTE3>(0);
        DataCopyPad(gO0[(uint32_t)((q0 + tb) * kk)], u.row64(),
                    {1u, (uint32_t)(nb * kk8 * 8), 0u, 0u, 0u});
""",
    """        PipeBarrier<PIPE_ALL>();              // S 补 -1 / V 铺 qi → 读 row32
        if (kW) {
            uint64_t nh = 0;
            GatherMask(u.spA.template ReinterpretCast<int32_t>(), u.row32,
                       u.msk.template ReinterpretCast<uint32_t>(), true, (uint32_t)(nb * rst), {1, 1, 0, 0}, nh);
            PipeBarrier<PIPE_V>();
            Cast(u.row64(), u.spA.template ReinterpretCast<int32_t>(), RoundMode::CAST_NONE,
                 (uint32_t)(nb * (int32_t)kk));
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE3>(0);
            WaitFlag<HardEvent::V_MTE3>(0);
            DataCopyPad(gO0[(uint32_t)((q0 + tb) * kk)], u.row64(),
                        {1u, (uint32_t)(nb * (int32_t)kk * 8), 0u, 0u, 0u});
        } else {
            Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8));
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE3>(0);    // `Cast`(V) → `DataCopyPad`(MTE3) 跨队列，PIPE_V 管不到
            WaitFlag<HardEvent::V_MTE3>(0);
            DataCopyPad(gO0[(uint32_t)((q0 + tb) * kk)], u.row64(),
                        {1u, (uint32_t)(nb * kk8 * 8), 0u, 0u, 0u});
        }
""",
    "E9b o0 tail",
)

for old, new, tag in EDITS:
    c = src.count(old)
    if c != 1:
        sys.exit("FAIL %s: count=%d" % (tag, c))
    src = src.replace(old, new, 1)

KER.write_text(src, encoding="utf-8", newline="\n")
b = KER.read_bytes()
print("kernel bytes %d -> %d (+%d)  CR=%d LF=%d" % (n0, len(b), len(b) - n0, b.count(b'\r'), b.count(b'\n')))
