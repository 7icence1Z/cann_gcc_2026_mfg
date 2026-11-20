# -*- coding: utf-8 -*-
"""P6 最终形态：本核份额 + 32 B 网格吸附 + 标量补边。文本改写一律走 Python（AGENTS §7 第 1 条）。"""
import pathlib
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "ops" / "radius" / "v373-ntab"
DST = ROOT / "build" / "devlab" / "research" / "c6" / "pkg_p6"

TCH = 2048

if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

p = DST / "op_kernel" / "radius.cpp"
s = p.read_bytes().decode("utf-8")
assert "\r\n" not in s

# ---- ① NB 常量旁加 P6 分块宽度 ----
old1 = "template <int DD>\nstruct GrdChunk {"
assert s.count(old1) == 1
s = s.replace(old1, (
    "// [v375 · P6] 空槽铺底 DMA 的分块宽度（单位 = 槽 = 8 B）：%d 槽 = %d KB UB。\n" % (TCH, TCH * 8 // 1024)
    + "//   必须能被 4 整除（4 槽 = 32 B），否则分块会破坏段内 32 B 网格。\n"
    + "enum { P6_TCH = %d };\n\n" % TCH + old1))

# ---- ② UB 末尾追加源缓冲 ----
old2 = ("    const uint32_t oQFL = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);\n"
        "    const uint32_t ubEnd = cur;")
assert s.count(old2) == 1
s = s.replace(old2, (
    "    const uint32_t oQFL = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);\n"
    "    // [v375 · P6] 空槽铺底 DMA 的源缓冲（整段 -1）。**追加在末尾**：上面每个槽的偏移一字不动\n"
    "    //   ⇒ 其余 7 格的 UB 布局零位移（AGENTS §5 第 5 条）。\n"
    "    const uint32_t oTAIL = cur; cur = ((cur + (uint32_t)(P6_TCH * 8) + 63u) & ~63u);\n"
    "    const uint32_t ubEnd = cur;"))

# ---- ③ 铺底代码 ----
old3 = "    for (uint32_t e = 0; e < ntab; ++e) { ixs.SetValue(e, (int32_t)e); }\n"
assert s.count(old3) == 1
BLOCK = r"""
    // ===== [v375 · P6] 空槽 (-1,-1) 收尾：逐槽标量 GM 写 ⇒ 本核槽段一次性 DMA 铺底 =====
    // 病根（真机实测，build/research/speed2/c6.md §1）：空槽收尾是**逐槽标量 GM 写**
    //   （≈34 cycle/槽/查询），基线 K=4→63 时长 301.7→883.1 µs **严格线性 +9.9 µs/槽**（n=2048, m=20000）
    //   ⇒ K=32、命中 3/查询时它占全部时间 ~47%。
    // 做法：本核**自己那批查询**的槽段先整体铺 -1，命中槽由后面的标量写覆盖，删掉逐槽收尾。
    // ⚠ 三个必须踩住的坑（本炮第一版全部踩中）：
    //   ① 快路（off==0 && k&7==0，L1536-1551）把 a*/b* 写成**整条行 [0,e)** 而不是本核份额；
    //      照抄 a*/b* 会让 40 个核各铺一遍全表 = 写放大 40× + 写-写踩踏（实测 m=75 时 mis=2）。
    //      ⇒ 份额取**交集** [max(a*,qs0*kk), min(b*,qs1*kk))。慢路的 a*/b* 本身带 ≤7 槽余量，
    //      取交后恰好等于本核查询区间，语义不变（余量那几槽由邻核负责，原本就重叠覆盖）。
    //   ② 32 B 写粒度（AGENTS §4 第 1 条）：段两端按**绝对字节地址**吸附到 32 B 网格，
    //      网格外 ≤3 槽/端用标量 RadiusPut 补（每核总量 ≤12 槽，可忽略）。
    //   ③ K>=64 的三格（c3/c4/c5）命中稠密 ⇒ 铺底会把命中槽白写一遍（实测 hits~40 慢 14.5%）
    //      ⇒ 门控 `kk < 64` fail-closed 回逐槽标量。
    // 原语形态逐字抄第 162 炮 v372-burstsink L1357-1373（真机 8/8 Pass）：
    //   `SetFlag<S_MTE3>` → `DataCopyPad(GlobalTensor<int64_t>[slot], LocalTensor<int64_t>, cp)` → `SetFlag<MTE3_S>`。
    bool p6Tail = true;
    {
        const uint64_t pb0 = reinterpret_cast<uint64_t>(a.o0);
        const uint64_t pb1 = reinterpret_cast<uint64_t>(a.o1);
        const int64_t qlo = qs0 * kk;
        const int64_t qhi = qs1 * kk;
        int64_t l0 = (a0 > qlo) ? a0 : qlo;
        int64_t h0 = (b0 < qhi) ? b0 : qhi;
        int64_t l1 = (a1 > qlo) ? a1 : qlo;
        int64_t h1 = (b1 < qhi) ? b1 : qhi;
        // 吸附到 32 B 网格（网格外留给标量补边）
        int64_t g0h = l0; int64_t g0t = h0;
        int64_t g1h = l1; int64_t g1t = h1;
        if (h0 > l0) {
            const uint32_t o0b = (uint32_t)((pb0 + (uint64_t)(l0 * 8)) & 31u) >> 3;
            g0h = l0 + (int64_t)((4u - o0b) & 3u);
            g0t = h0 - (int64_t)(((uint32_t)((pb0 + (uint64_t)(h0 * 8)) & 31u)) >> 3);
            if (g0t - g0h < 4) { g0h = l0; g0t = l0; }        // 段太短 ⇒ 整段走标量
        } else { g0h = l0; g0t = l0; }
        if (h1 > l1) {
            const uint32_t o1b = (uint32_t)((pb1 + (uint64_t)(l1 * 8)) & 31u) >> 3;
            g1h = l1 + (int64_t)((4u - o1b) & 3u);
            g1t = h1 - (int64_t)(((uint32_t)((pb1 + (uint64_t)(h1 * 8)) & 31u)) >> 3);
            if (g1t - g1h < 4) { g1h = l1; g1t = l1; }
        } else { g1h = l1; g1t = l1; }
        if (kk > 0 && kk < 64 && (g0t > g0h || g1t > g1h)) {
            const uint32_t tch = (uint32_t)P6_TCH;
            LocalTensor<int64_t> tb(TPosition::VECCALC, oTAIL, tch);
            for (uint32_t t = 0; t < tch; ++t) { tb.SetValue(t, (int64_t)-1); }
            SetFlag<HardEvent::S_MTE3>(0);
            WaitFlag<HardEvent::S_MTE3>(0);
            GlobalTensor<int64_t> g0b;
            GlobalTensor<int64_t> g1b;
            g0b.SetGlobalBuffer(a.o0);
            g1b.SetGlobalBuffer(a.o1);
            for (int64_t s = g0h; s < g0t; s += (int64_t)tch) {
                int64_t len = g0t - s;
                if (len > (int64_t)tch) { len = (int64_t)tch; }
                DataCopyExtParams cp;
                cp.blockCount = (uint16_t)1u;
                cp.blockLen = (uint32_t)(len * 8);
                cp.srcStride = 0u;
                cp.dstStride = 0u;
                cp.rsv = 0u;
                DataCopyPad(g0b[s], tb, cp);
            }
            for (int64_t s = g1h; s < g1t; s += (int64_t)tch) {
                int64_t len = g1t - s;
                if (len > (int64_t)tch) { len = (int64_t)tch; }
                DataCopyExtParams cp;
                cp.blockCount = (uint16_t)1u;
                cp.blockLen = (uint32_t)(len * 8);
                cp.srcStride = 0u;
                cp.dstStride = 0u;
                cp.rsv = 0u;
                DataCopyPad(g1b[s], tb, cp);
            }
            SetFlag<HardEvent::MTE3_S>(0);
            WaitFlag<HardEvent::MTE3_S>(0);
            // 网格外补边（每端 ≤3 槽，且都在 [a*,b*) 内 ⇒ RadiusPut 的守卫照旧）
            for (int64_t s = l0; s < g0h; ++s) { RadiusPut(a.o0, a.o1, s, -1, -1, a0, b0, a1, b1); }
            for (int64_t s = g0t; s < h0; ++s) { RadiusPut(a.o0, a.o1, s, -1, -1, a0, b0, a1, b1); }
            for (int64_t s = l1; s < g1h; ++s) { RadiusPut(a.o0, a.o1, s, -1, -1, a0, b0, a1, b1); }
            for (int64_t s = g1t; s < h1; ++s) { RadiusPut(a.o0, a.o1, s, -1, -1, a0, b0, a1, b1); }
            p6Tail = false;
        }
    }
"""
s = s.replace(old3, old3 + BLOCK)

# ---- ④ 逐槽收尾加兜底门 ----
old4 = """        // ---- 空槽收尾：(-1,-1)（第 125 炮定案，v332 同口径）----
        for (int64_t q = 0; q < nq; ++q) {"""
assert s.count(old4) == 1
s = s.replace(old4, """        // ---- 空槽收尾：(-1,-1)（第 125 炮定案，v332 同口径）----
        // [v375 · P6] 铺底已由 DMA 完成 ⇒ 这里只在门控/对齐不过时兜底（fail-closed，逐字节同基线）。
        if (p6Tail) for (int64_t q = 0; q < nq; ++q) {""")

assert "\r\n" not in s
p.write_bytes(s.encode("utf-8"))
print("ok bytes=%d" % len(s.encode("utf-8")))
